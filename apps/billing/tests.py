import json
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.inventory.models import Product, Supplier
from apps.reorders.models import ReorderRequest, SupplierNotification

from .models import Customer, Invoice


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

    def test_customer_name_is_escaped_on_pages(self):
        Customer.objects.create(name="Evil &lt;b&gt;", phone="01700000009")
        c = Customer.objects.create(name="Bob", phone="01700000010")
        Customer.objects.filter(pk=c.pk).update(name="<script>alert(1)</script>")
        resp = self.client.get(reverse("billing:customer_list"))
        self.assertNotContains(resp, "<script>alert(1)</script>")
        self.assertContains(resp, "&lt;script&gt;")
