import json
from datetime import timedelta
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.billing.models import Invoice
from apps.billing.services import create_invoice
from apps.core.models import Notification
from apps.reorders.models import ReorderRequest
from apps.reorders.services import mark_received

from .models import Product, StockMovement
from .services import adjust_stock, remove_expired_stock


class InventoryTests(TestCase):
    def setUp(self):
        self.manager = User.objects.create_user("boss", password="Pass-12345", role=User.Role.MANAGER)
        self.client.force_login(self.manager)

    def product_data(self, **kw):
        data = {"name": "Rice", "sku": "rice 5kg", "price": "100", "cost_price": "80", "quantity": "10",
                "reorder_level": "2", "reorder_quantity": "10", "description": ""}
        data.update(kw)
        return data

    def test_create_product_server_side_validation(self):
        resp = self.client.post(reverse("inventory:product_create"), self.product_data(price="50"))
        self.assertEqual(resp.status_code, 200)  # cost > price rejected
        self.assertFalse(Product.objects.exists())
        resp = self.client.post(reverse("inventory:product_create"), self.product_data())
        p = Product.objects.get()
        self.assertEqual(p.sku, "RICE-5KG")
        self.assertRedirects(resp, reverse("inventory:product_detail", args=[p.pk]))
        self.assertEqual(StockMovement.objects.get().reason, StockMovement.Reason.INITIAL)

    def test_rejects_non_image_upload(self):
        fake = SimpleUploadedFile("evil.png", b"not really an image", content_type="image/png")
        resp = self.client.post(reverse("inventory:product_create"), {**self.product_data(), "image": fake})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Product.objects.exists())

    def test_stock_adjust_cannot_go_negative(self):
        p = Product.objects.create(name="Tea", sku="T", price=Decimal("10"), quantity=3, reorder_level=0)
        resp = self.client.post(reverse("inventory:stock_adjust", args=[p.pk]), {"change": "-5", "reason": "adjustment"})
        self.assertEqual(resp.status_code, 200)
        resp = self.client.post(reverse("inventory:stock_adjust", args=[p.pk]), {"change": "7", "reason": "restock"})
        p.refresh_from_db()
        self.assertEqual(p.quantity, 10)

    def test_sql_injection_attempt_in_search_is_harmless(self):
        Product.objects.create(name="Tea", sku="T", price=Decimal("10"), quantity=3)
        resp = self.client.get(reverse("inventory:product_list"), {"q": "' OR 1=1 --"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.context["page_obj"]), 0)


class ExpiryTests(TestCase):
    def setUp(self):
        self.manager = User.objects.create_user("boss", password="Pass-12345", role=User.Role.MANAGER)
        self.cashier = User.objects.create_user("cash", password="Pass-12345", role=User.Role.CASHIER)
        self.client.force_login(self.manager)
        self.today = timezone.localdate()

    def day(self, days):
        return self.today + timedelta(days=days)

    def product(self, name="Milk", quantity=10, expires_in=None, **kw):
        kw = {"price": Decimal("100"), "reorder_level": 0, "reorder_quantity": 20, **kw}
        p = Product.objects.create(name=name, sku=name.upper(), quantity=quantity, **kw)
        if expires_in is not None:
            p.batches.update(expires_on=self.day(expires_in))
        return p

    def stock(self, product):
        """[(units, days until expiry), ...] of what is left, and the total must match the product."""
        product.refresh_from_db()
        batches = product.batches.filter(quantity__gt=0)
        self.assertEqual(sum(b.quantity for b in batches), product.quantity)
        return [(b.quantity, b.days_left) for b in batches]

    def sell(self, product, quantity, **kw):
        return create_invoice(cashier=self.cashier, items=[{"product_id": product.pk, "quantity": quantity}], **kw)

    def listed(self):
        return [p.name for p in self.client.get(reverse("inventory:product_list")).context["page_obj"]]

    def test_new_product_expires_30_days_after_it_is_listed(self):
        self.client.post(reverse("inventory:product_create"), {
            "name": "Milk", "sku": "MILK", "price": "100", "cost_price": "80", "quantity": "10",
            "reorder_level": "2", "reorder_quantity": "10", "description": ""})
        self.assertEqual(self.stock(Product.objects.get()), [(10, 30)])

    def test_received_reorder_expires_30_days_after_it_arrives(self):
        p = self.product(quantity=3, expires_in=5, reorder_level=5)
        mark_received(ReorderRequest.objects.get(product=p), user=self.manager)
        self.assertEqual(self.stock(p), [(3, 5), (20, 30)])

    def test_discount_starts_10_days_before_expiry(self):
        for days, near in ((11, 0), (10, 10), (0, 10)):
            self.assertEqual(self.product(f"P{days}", expires_in=days).near_expiry_units, near, days)

    def test_older_units_are_sold_first_and_only_they_are_discounted(self):
        p = self.product(quantity=3, expires_in=5)
        adjust_stock(p, 10, StockMovement.Reason.RESTOCK)
        invoice = self.sell(p, 5, discount=10)
        self.assertEqual([(i.quantity, i.unit_price, i.line_total, i.expiry_percent) for i in invoice.items.all()],
                         [(3, Decimal("90.00"), Decimal("270.00"), 10), (2, Decimal("100"), Decimal("200.00"), 0)])
        self.assertEqual((invoice.subtotal, invoice.total), (Decimal("470.00"), Decimal("460.00")))
        self.assertEqual(self.stock(p), [(8, 30)])
        self.assertContains(self.client.get(reverse("billing:invoice_detail", args=[invoice.pk])), "10% off, near expiry", 1)
        self.assertEqual(self.client.get(reverse("billing:invoice_pdf", args=[invoice.pk])).status_code, 200)

    def test_search_sends_the_discount_to_the_invoice_page(self):
        self.product(quantity=3, expires_in=5, price=Decimal("12.55"))
        row = self.client.get(reverse("billing:product_search"), {"q": "milk"}).json()["results"][0]
        self.assertEqual((row["price"], row["near_price"], row["near_stock"], row["near_percent"]), ("12.55", "11.30", 3, 10))

    def test_near_expiry_page_for_both_roles(self):
        self.product("Milk", expires_in=4)
        self.product("Rice", expires_in=20)
        self.assertContains(self.client.get(reverse("core:manager_dashboard")), "1 product expires within 10 days")
        for user in (self.manager, self.cashier):
            self.client.force_login(user)
            page = self.client.get(reverse("inventory:near_expiry"))
            self.assertEqual([b.product.name for b in page.context["batches"]], ["Milk"])
            self.assertContains(page, "4 days left")
            self.assertContains(self.client.get(reverse("inventory:product_list")), "10% off")

    def test_expired_product_leaves_the_list_and_is_reordered_then_returns(self):
        p = self.product("Milk", expires_in=-1)
        self.product("Rice", expires_in=0)  # the expiry date itself is still a good day
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.listed(), ["Rice"])
        self.assertEqual(self.stock(p), [])
        self.assertEqual(p.expired_on, self.day(-1))
        self.assertEqual(p.movements.get(reason="expired").change, -10)
        self.assertTrue(Notification.objects.filter(user=self.manager, title="Milk expired").exists())
        self.assertEqual(self.client.get(reverse("billing:product_search"), {"q": "milk"}).json()["results"], [])
        self.assertContains(self.client.get(reverse("inventory:near_expiry")), "Waiting for delivery")
        self.assertContains(self.client.get(reverse("inventory:product_detail", args=[p.pk])), "All stock expired on")
        self.client.post(reverse("reorders:reorder_update_status", args=[p.reorder_requests.get().pk]), {"status": "received"})
        self.assertEqual(self.stock(p), [(20, 30)])
        self.assertEqual(self.listed(), ["Milk", "Rice"])
        self.sell(p, 20)  # sold out is not the same as expired: it stays in the list
        self.assertEqual(self.listed(), ["Milk", "Rice"])

    def test_product_with_newer_stock_stays_with_only_that_stock(self):
        p = self.product(quantity=3, expires_in=5)
        adjust_stock(p, 10, StockMovement.Reason.RESTOCK)
        p.batches.filter(quantity=3).update(expires_on=self.day(-1))
        self.assertEqual(self.listed(), ["Milk"])
        self.assertEqual(self.stock(p), [(10, 30)])

    def test_expired_stock_cannot_be_sold(self):
        p = self.product(expires_in=-1)
        with self.assertRaisesMessage(Exception, "Not enough stock for Milk"):
            self.sell(p, 1)
        self.assertFalse(Invoice.objects.exists())

    def test_receiving_an_open_reorder_after_expiry_does_not_order_twice(self):
        p = self.product(quantity=3, expires_in=-1, reorder_level=5)
        mark_received(p.reorder_requests.get(), user=self.manager)
        self.assertEqual(self.stock(p), [(20, 30)])
        self.assertEqual(p.reorder_requests.count(), 1)

    def test_correction_joins_the_newest_delivery_and_removal_takes_the_oldest(self):
        p = self.product(quantity=3, expires_in=5)
        adjust_stock(p, 10, StockMovement.Reason.RESTOCK)
        adjust_stock(p, 2, StockMovement.Reason.ADJUSTMENT)
        adjust_stock(p, -4, StockMovement.Reason.DAMAGED)
        self.assertEqual(self.stock(p), [(11, 30)])

    def test_quantity_changed_elsewhere_is_repaired(self):
        p = self.product(quantity=10, expires_in=5)
        Product.objects.filter(pk=p.pk).update(quantity=4)
        self.sell(p, 1)
        self.assertEqual(self.stock(p), [(3, 5)])
        Product.objects.filter(pk=p.pk).update(quantity=8)
        self.sell(p, 1)
        self.assertEqual(self.stock(p), [(2, 5), (5, 30)])

    def test_stock_without_an_expiry_date_never_expires(self):
        p = self.product()
        p.batches.update(expires_on=None)
        remove_expired_stock()
        self.assertEqual(self.stock(p), [(10, None)])
        self.assertEqual(self.sell(p, 1).total, Decimal("100"))

    def test_manager_changes_an_expiry_date(self):
        p = self.product()
        url = reverse("inventory:batch_expiry", args=[p.batches.get().pk])
        self.client.post(url, {"expires_on": self.day(5).isoformat()})
        self.assertEqual(self.stock(p), [(10, 5)])
        for bad in (self.day(-1).isoformat(), "nonsense"):
            self.client.post(url, {"expires_on": bad})
            self.assertEqual(self.stock(p), [(10, 5)])
        self.client.force_login(self.cashier)
        self.assertEqual(self.client.post(url, {"expires_on": ""}).status_code, 403)
        self.assertNotContains(self.client.get(reverse("inventory:product_detail", args=[p.pk])), 'name="expires_on"')

    # ---------- the customer chooses near-expiry or later-date stock ----------
    def _cola(self):
        p = self.product("Cola", quantity=3, expires_in=4, price=Decimal("80"))
        adjust_stock(p, 48, StockMovement.Reason.RESTOCK)
        return p

    def _post(self, product, *rows):
        items = [{"product_id": product.pk, "kind": kind, "quantity": qty} for kind, qty in rows]
        return self.client.post(reverse("billing:invoice_create"), {"items_json": json.dumps(items), "discount": "0"})

    def test_customer_can_choose_later_date_near_expiry_or_both(self):
        p = self._cola()
        for user in (self.cashier, self.manager):
            self.client.force_login(user)
            self._post(p, ("later", 2))
            self.assertEqual(Invoice.objects.latest("pk").total, Decimal("160.00"))
        self.assertEqual(self.stock(p), [(3, 4), (44, 30)])
        self._post(p, ("near", 1), ("later", 2))
        invoice = Invoice.objects.latest("pk")
        self.assertEqual([(i.quantity, i.line_total, i.expiry_percent) for i in invoice.items.all()],
                         [(1, Decimal("72.00"), 10), (2, Decimal("160.00"), 0)])
        self.assertEqual(self.stock(p), [(2, 4), (42, 30)])
        self.assertEqual(p.movements.filter(note=invoice.number).get().change, -3)

    def test_cannot_take_more_than_the_chosen_stock_has(self):
        p = self._cola()
        self.assertContains(self._post(p, ("near", 4)), "Only 3 near-expiry Cola left")
        self.assertContains(self._post(p, ("later", 49)), "Only 48 Cola with a later expiry date left")
        self.assertContains(self._post(p, ("near", 3), ("later", 49)), "Not enough stock for Cola")
        self.assertContains(self._post(p, ("bogus", 1)), "Every item needs a valid product")
        self.assertFalse(Invoice.objects.exists())
        self.assertEqual(self.stock(p), [(3, 4), (48, 30)])

    def test_search_sends_both_expiry_dates(self):
        self._cola()
        row = self.client.get(reverse("billing:product_search"), {"q": "cola"}).json()["results"][0]
        self.assertEqual((row["near_expires"], row["later_expires"]),
                         (f"{self.day(4):%d %b %Y}", f"{self.day(30):%d %b %Y}"))
