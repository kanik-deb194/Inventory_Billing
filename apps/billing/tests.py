import json
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.inventory.models import Product, Supplier
from apps.reorders.models import ReorderRequest, SupplierNotification

from .models import Customer, Invoice, Voucher


class InvoiceTests(TestCase):
    def setUp(self):
        self.cashier = User.objects.create_user("cash", password="Pass-12345", role=User.Role.CASHIER)
        self.other = User.objects.create_user("cash2", password="Pass-12345", role=User.Role.CASHIER)
        self.supplier = Supplier.objects.create(name="Supp", email="s@example.com")
        self.rice = Product.objects.create(name="Rice", sku="R1", price=Decimal("100.00"), quantity=20,
                                           reorder_level=5, reorder_quantity=30, supplier=self.supplier)
        self.tea = Product.objects.create(name="Tea", sku="T1", price=Decimal("12.50"), quantity=3,
                                          reorder_level=1, supplier=self.supplier)
        self.client.force_login(self.cashier)

    def post_invoice(self, items, **extra):
        data = {"items_json": json.dumps(items), "discount": "0", **extra}
        return self.client.post(reverse("billing:invoice_create"), data)

    def test_invoice_adds_total_and_reduces_stock(self):
        resp = self.post_invoice([{"product_id": self.rice.pk, "quantity": 2, "price": "0.01"},
                                  {"product_id": self.tea.pk, "quantity": 1}], discount="5")
        invoice = Invoice.objects.get()
        self.assertRedirects(resp, reverse("billing:invoice_detail", args=[invoice.pk]))
        # price from the browser is ignored; database price is used
        self.assertEqual(invoice.subtotal, Decimal("212.50"))
        self.assertEqual(invoice.total, Decimal("207.50"))
        self.assertEqual(invoice.number, f"INV-{invoice.pk:06d}")
        self.rice.refresh_from_db(); self.tea.refresh_from_db()
        self.assertEqual((self.rice.quantity, self.tea.quantity), (18, 2))

    def test_not_enough_stock_saves_nothing(self):
        resp = self.post_invoice([{"product_id": self.rice.pk, "quantity": 2},
                                  {"product_id": self.tea.pk, "quantity": 99}])
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Not enough stock for Tea")
        self.assertFalse(Invoice.objects.exists())
        self.rice.refresh_from_db()
        self.assertEqual(self.rice.quantity, 20)

    def test_discount_cannot_exceed_subtotal(self):
        self.post_invoice([{"product_id": self.tea.pk, "quantity": 1}], discount="50")
        self.assertFalse(Invoice.objects.exists())

    def test_bad_items_json_is_rejected(self):
        for bad in ["not json", "{}", "[]", '[{"product_id": "x", "quantity": 1}]', '[{"product_id": 1, "quantity": 0}]']:
            resp = self.client.post(reverse("billing:invoice_create"), {"items_json": bad})
            self.assertEqual(resp.status_code, 200)
        self.assertFalse(Invoice.objects.exists())

    def test_low_stock_creates_auto_reorder_and_notifies_supplier(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.post_invoice([{"product_id": self.rice.pk, "quantity": 16}])
        reorder = ReorderRequest.objects.get(product=self.rice)
        self.assertTrue(reorder.auto_created)
        self.assertEqual(reorder.status, ReorderRequest.Status.SENT)
        self.assertEqual(reorder.quantity, 30)
        self.assertEqual(SupplierNotification.objects.filter(reorder=reorder).count(), 1)
        # A second sale doesn't create a duplicate request
        with self.captureOnCommitCallbacks(execute=True):
            self.post_invoice([{"product_id": self.rice.pk, "quantity": 1}])
        self.assertEqual(ReorderRequest.objects.filter(product=self.rice).count(), 1)

    def test_cashier_only_sees_own_invoices(self):
        self.post_invoice([{"product_id": self.rice.pk, "quantity": 1}])
        invoice = Invoice.objects.get()
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("billing:invoice_detail", args=[invoice.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("billing:invoice_pdf", args=[invoice.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("billing:invoice_list")), invoice.number)

    def test_search_by_customer_and_date(self):
        customer = Customer.objects.create(name="Rahim Uddin", phone="01712345601")
        self.post_invoice([{"product_id": self.rice.pk, "quantity": 1}], customer=customer.pk)
        self.post_invoice([{"product_id": self.rice.pk, "quantity": 1}])
        resp = self.client.get(reverse("billing:invoice_list"), {"q": "rahim"})
        self.assertEqual(len(resp.context["page_obj"]), 1)
        resp = self.client.get(reverse("billing:invoice_list"), {"date_from": "2000-01-01", "date_to": "2000-01-02"})
        self.assertEqual(len(resp.context["page_obj"]), 0)

    def test_product_search_json(self):
        data = self.client.get(reverse("billing:product_search"), {"q": "ric"}).json()
        self.assertEqual(data["results"][0]["name"], "Rice")
        self.assertEqual(data["results"][0]["stock"], 20)

    def test_customer_search_by_name_and_phone_for_both_roles(self):
        rahim = Customer.objects.create(name="Rahim Uddin", phone="01712-345601")
        Customer.objects.create(name="Karim", phone="01800000000")
        manager = User.objects.create_user("boss", password="Pass-12345", role=User.Role.MANAGER)
        url = reverse("billing:customer_search")
        for user in (self.cashier, manager):
            self.client.force_login(user)
            for q in ("rahim", "01712-34", "01712345601"):
                self.assertEqual([r["id"] for r in self.client.get(url, {"q": q}).json()["results"]], [rahim.pk])
            self.assertEqual(self.client.get(url).json()["results"], [])
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_invoice_is_walk_in_unless_a_customer_is_picked(self):
        self.assertContains(self.client.get(reverse("billing:invoice_create")), "Walk-in customer")
        self.post_invoice([{"product_id": self.rice.pk, "quantity": 1}], customer="")
        self.assertIsNone(Invoice.objects.get().customer)

    def test_picked_customer_is_kept_after_an_error(self):
        customer = Customer.objects.create(name="Rahim Uddin", phone="01712345601")
        resp = self.post_invoice([{"product_id": self.tea.pk, "quantity": 99}], customer=customer.pk)
        self.assertContains(resp, f'data-id="{customer.pk}"')
        self.assertContains(resp, "Rahim Uddin")
        resp = self.post_invoice([{"product_id": self.rice.pk, "quantity": 1}], customer=999999)
        self.assertContains(resp, "That customer no longer exists.")

    # ---------- vouchers ----------
    def _voucher_setup(self):
        self.manager = User.objects.create_user("boss", password="Pass-12345", role=User.Role.MANAGER)
        self.rahim = Customer.objects.create(name="Rahim Uddin", phone="01712345601")
        self.client.force_login(self.manager)
        return Voucher.objects.get(percent=20)

    def test_demo_vouchers_are_in_the_database(self):
        self.assertEqual(list(Voucher.objects.values_list("percent", flat=True)), [5, 15, 20, 35])

    def test_voucher_reduces_total_after_the_discount(self):
        voucher = self._voucher_setup()
        self.post_invoice([{"product_id": self.rice.pk, "quantity": 2}], discount="10", customer=self.rahim.pk, voucher=voucher.pk)
        invoice = Invoice.objects.get()
        self.assertEqual((invoice.manual_discount, invoice.voucher_discount), (Decimal("10.00"), Decimal("38.00")))
        self.assertEqual((invoice.discount, invoice.total), (Decimal("48.00"), Decimal("152.00")))
        self.assertContains(self.client.get(reverse("billing:invoice_detail", args=[invoice.pk])), f"{voucher.name} (20%)")
        self.assertEqual(self.client.get(reverse("billing:invoice_pdf", args=[invoice.pk])).status_code, 200)

    def test_same_voucher_only_once_per_customer(self):
        voucher = self._voucher_setup()
        items = [{"product_id": self.rice.pk, "quantity": 1}]
        self.post_invoice(items, customer=self.rahim.pk, voucher=voucher.pk)
        resp = self.post_invoice(items, customer=self.rahim.pk, voucher=voucher.pk)
        self.assertContains(resp, "has already used the")
        self.assertEqual(Invoice.objects.count(), 1)
        with self.assertRaises(IntegrityError), transaction.atomic():  # the database refuses it too
            Invoice.objects.create(customer=self.rahim, cashier=self.manager, voucher=voucher)
        listed = self.client.get(reverse("billing:customer_vouchers", args=[self.rahim.pk])).json()["results"]
        self.assertEqual([v["percent"] for v in listed if v["used_on"]], [20])
        # another voucher for the same customer, and the same voucher for another customer, are fine
        karim = Customer.objects.create(name="Karim", phone="01800000000")
        self.post_invoice(items, customer=self.rahim.pk, voucher=Voucher.objects.get(percent=5).pk)
        self.post_invoice(items, customer=karim.pk, voucher=voucher.pk)
        self.assertEqual(Invoice.objects.count(), 3)

    def test_cashier_cannot_use_vouchers(self):
        voucher = self._voucher_setup()
        self.assertContains(self.client.get(reverse("billing:invoice_create")), 'id="voucher-open"')
        self.client.force_login(self.cashier)
        self.assertNotContains(self.client.get(reverse("billing:invoice_create")), "oucher")
        self.assertEqual(self.client.get(reverse("billing:customer_vouchers", args=[self.rahim.pk])).status_code, 403)
        resp = self.post_invoice([{"product_id": self.rice.pk, "quantity": 1}], customer=self.rahim.pk, voucher=voucher.pk)
        self.assertContains(resp, "Only a manager can apply a voucher.")
        self.assertFalse(Invoice.objects.exists())

    def test_voucher_needs_a_saved_customer(self):
        voucher = self._voucher_setup()
        resp = self.post_invoice([{"product_id": self.rice.pk, "quantity": 1}], voucher=voucher.pk)
        self.assertContains(resp, "Choose a saved customer before applying a voucher.")
        self.assertFalse(Invoice.objects.exists())

    def test_manager_creates_a_voucher(self):
        self._voucher_setup()
        url = reverse("billing:voucher_list")
        self.assertContains(self.client.get(reverse("core:manager_dashboard")), f'href="{url}"')
        self.assertRedirects(self.client.post(url, {"name": "Eid Special", "percent": 25, "is_active": "on"}), url)
        self.assertTrue(Voucher.objects.get(name="Eid Special", percent=25).is_active)
        for bad in ({"name": "eid special", "percent": 10}, {"name": "Zero", "percent": 0},
                    {"name": "Big", "percent": 101}, {"name": "", "percent": 10}):
            self.assertEqual(self.client.post(url, bad).status_code, 200)
        self.assertEqual(Voucher.objects.count(), 5)

    def test_inactive_voucher_cannot_be_used_until_active_again(self):
        voucher = self._voucher_setup()
        url = reverse("billing:voucher_set_active", args=[voucher.pk])
        listing = reverse("billing:customer_vouchers", args=[self.rahim.pk])
        items = [{"product_id": self.rice.pk, "quantity": 1}]
        self.client.post(url, {"active": "0"})
        self.assertNotIn(20, [v["percent"] for v in self.client.get(listing).json()["results"]])
        resp = self.post_invoice(items, customer=self.rahim.pk, voucher=voucher.pk)
        self.assertContains(resp, "That voucher is no longer available.")
        self.client.post(url, {"active": "1"})
        self.post_invoice(items, customer=self.rahim.pk, voucher=voucher.pk)
        self.assertEqual(Invoice.objects.get().voucher, voucher)

    def test_deleted_voucher_leaves_the_list_but_old_invoices_keep_it(self):
        used, unused = self._voucher_setup(), Voucher.objects.get(percent=5)
        self.post_invoice([{"product_id": self.rice.pk, "quantity": 1}], customer=self.rahim.pk, voucher=used.pk)
        for voucher in (used, unused):
            self.client.post(reverse("billing:voucher_delete", args=[voucher.pk]))
        self.assertFalse(Voucher.objects.filter(pk=unused.pk).exists())
        page = self.client.get(reverse("billing:voucher_list"))
        self.assertEqual([v.percent for v in page.context["vouchers"]], [15, 35])
        invoice = Invoice.objects.get()
        self.assertContains(self.client.get(reverse("billing:invoice_detail", args=[invoice.pk])), f"{used.name} (20%)")
        self.assertEqual(invoice.total, Decimal("80.00"))
        # the name is free again, and a hidden voucher can't be switched back on
        self.client.post(reverse("billing:voucher_list"), {"name": used.name, "percent": 10, "is_active": "on"})
        self.assertTrue(Voucher.objects.filter(name=used.name, percent=10).exists())
        self.assertEqual(self.client.post(reverse("billing:voucher_set_active", args=[used.pk]), {"active": "1"}).status_code, 404)

    def test_voucher_search_by_name_and_rate(self):
        self._voucher_setup()
        Voucher.objects.create(name="Student Special", percent=50)
        for q, expected in {"": [5, 15, 20, 35, 50], "GOLD": [35], "35": [35], "5": [5, 50], "5%": [5],
                            "15 %": [15], "zzz": []}.items():
            resp = self.client.get(reverse("billing:voucher_list"), {"q": q})
            self.assertEqual([v.percent for v in resp.context["vouchers"] if v.matches], expected, q)

    def test_cashier_cannot_manage_vouchers(self):
        voucher = self._voucher_setup()
        self.client.force_login(self.cashier)
        self.assertEqual(self.client.get(reverse("billing:voucher_list")).status_code, 403)
        self.assertEqual(self.client.post(reverse("billing:voucher_list"), {"name": "X", "percent": 90}).status_code, 403)
        for name in ("voucher_set_active", "voucher_delete"):
            self.assertEqual(self.client.post(reverse(f"billing:{name}", args=[voucher.pk])).status_code, 403)
        self.assertEqual(Voucher.objects.filter(is_active=True).count(), 4)

    def test_customer_name_is_escaped_on_pages(self):
        Customer.objects.create(name="Evil &lt;b&gt;", phone="01700000009")
        c = Customer.objects.create(name="Bob", phone="01700000010")
        Customer.objects.filter(pk=c.pk).update(name="<script>alert(1)</script>")
        resp = self.client.get(reverse("billing:customer_list"))
        self.assertNotContains(resp, "<script>alert(1)</script>")
        self.assertContains(resp, "&lt;script&gt;")
