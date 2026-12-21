from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.inventory.models import Product, Supplier

from apps.core.models import Notification

from .models import ReorderRequest


class ReorderTests(TestCase):
    def setUp(self):
        self.manager = User.objects.create_user("boss", password="Pass-12345", role=User.Role.MANAGER)
        self.supplier = Supplier.objects.create(name="Supp", phone="01711111111", email="orders@supp.com")
        self.client.force_login(self.manager)

    def test_creating_a_low_product_creates_request_and_emails_supplier(self):
        with self.captureOnCommitCallbacks(execute=True):
            p = Product.objects.create(name="Milk", sku="M1", price=Decimal("90"), quantity=2,
                                       reorder_level=5, reorder_quantity=20, supplier=self.supplier)
        r = ReorderRequest.objects.get(product=p)
        self.assertEqual(r.status, ReorderRequest.Status.SENT)
        self.assertTrue(r.notifications.get().delivered)
        self.assertTrue(Notification.objects.filter(user=self.manager, topic="reorder", kind="success").exists())

    def test_supplier_without_email_is_not_contacted_and_managers_are_told(self):
        phone_only = Supplier.objects.create(name="Phone Only", phone="01722222222")
        with self.captureOnCommitCallbacks(execute=True):
            p = Product.objects.create(name="Soap", sku="S1", price=Decimal("50"), quantity=1,
                                       reorder_level=5, reorder_quantity=20, supplier=phone_only)
        r = ReorderRequest.objects.get(product=p)
        self.assertEqual(r.status, ReorderRequest.Status.PENDING)
        self.assertFalse(r.notifications.exists())
        bell = Notification.objects.get(user=self.manager, topic="reorder")
        self.assertIn("has no email address. Call", bell.body)
        resp = self.client.get(reverse("reorders:reorder_detail", args=[r.pk]))
        self.assertContains(resp, "has no email address")

    def test_mark_received_adds_stock(self):
        with self.captureOnCommitCallbacks(execute=True):
            p = Product.objects.create(name="Milk", sku="M1", price=Decimal("90"), quantity=2,
                                       reorder_level=5, reorder_quantity=20, supplier=self.supplier)
        r = ReorderRequest.objects.get(product=p)
        resp = self.client.post(reverse("reorders:reorder_update_status", args=[r.pk]), {"status": "received"})
        self.assertEqual(resp.status_code, 302)
        p.refresh_from_db(); r.refresh_from_db()
        self.assertEqual(p.quantity, 22)
        self.assertEqual(r.status, ReorderRequest.Status.RECEIVED)

    def test_status_change_needs_post(self):
        p = Product.objects.create(name="Milk", sku="M1", price=Decimal("90"), quantity=2, reorder_level=5)
        r = ReorderRequest.objects.get(product=p)
        self.assertEqual(self.client.get(reverse("reorders:reorder_update_status", args=[r.pk])).status_code, 405)

    def test_check_low_stock_command(self):
        p = Product.objects.create(name="Milk", sku="M1", price=Decimal("90"), quantity=50, reorder_level=5)
        Product.objects.filter(pk=p.pk).update(quantity=1)  # bulk update skips signals
        out = StringIO()
        call_command("check_low_stock", stdout=out)
        self.assertIn("Created 1", out.getvalue())
        self.assertTrue(ReorderRequest.objects.filter(product=p).exists())


class SupplierEmailTests(TestCase):
    """The reorder email is real (through the configured backend) and personal to each supplier."""

    def setUp(self):
        from apps.inventory.models import Category

        self.manager = User.objects.create_user("boss", password="Pass-12345", role=User.Role.MANAGER)
        self.cat = Category.objects.create(name="Dairy")
        self.fresh = Supplier.objects.create(name="Fresh Farm", contact_person="Mitu Akter", email="mitu@freshfarm.test",
                                             address="Baghabari, Sirajganj")
        self.green = Supplier.objects.create(name="Green Valley", contact_person="Kamal Hossain", email="kamal@greenvalley.test")

    def _low(self, sku, supplier, **extra):
        with self.captureOnCommitCallbacks(execute=True):
            return Product.objects.create(name=f"Item {sku}", sku=sku, price=Decimal("90"), cost_price=Decimal("80"),
                                          quantity=2, reorder_level=5, reorder_quantity=20, supplier=supplier,
                                          category=self.cat, **extra)

    def test_each_supplier_gets_its_own_email_with_po_pdf(self):
        from django.core import mail

        self._low("MILK", self.fresh)
        self._low("RICE", self.green)
        self.assertEqual(len(mail.outbox), 2)
        first, second = mail.outbox
        self.assertEqual(first.to, ["mitu@freshfarm.test"])
        self.assertIn("Dear Mitu Akter", first.body)
        self.assertIn("Fresh Farm", first.body)
        self.assertIn("Item MILK", first.subject)
        self.assertIn("1600.00", first.body)                       # 20 x 80 estimated total
        self.assertIn("Dear Kamal Hossain", second.body)
        self.assertEqual(second.to, ["kamal@greenvalley.test"])
        name, content, mimetype = [a for a in first.attachments if not hasattr(a, "get_content_type")][0]
        self.assertEqual(mimetype, "application/pdf")
        self.assertTrue(content.startswith(b"%PDF"))
        html = first.alternatives[0][0]
        self.assertIn("Purchase order", html)
        n = ReorderRequest.objects.get(product__sku="MILK").notifications.get()
        self.assertEqual(n.recipient, "mitu@freshfarm.test")
        self.assertTrue(n.subject.startswith("Purchase order PO-"))

    def test_failed_email_is_recorded_and_request_stays_pending(self):
        from unittest import mock

        with mock.patch("apps.reorders.notifications.send_branded_email", side_effect=OSError("SMTP down")):
            p = self._low("MILK", self.fresh)
        r = ReorderRequest.objects.get(product=p)
        self.assertEqual(r.status, ReorderRequest.Status.PENDING)
        n = r.notifications.get()
        self.assertFalse(n.delivered)
        self.assertIn("Could not reach the mail server", n.error)
        self.assertTrue(Notification.objects.filter(user=self.manager, kind="danger").exists())

    def test_demo_addresses_are_never_sent_to_by_the_real_backend(self):
        from django.core import mail as django_mail

        from apps.core.mail import DemoAddressError, LoggingSMTPBackend
        from apps.core.models import OutboxMessage

        backend = LoggingSMTPBackend(host="localhost", port=1, fail_silently=False)
        message = django_mail.EmailMessage("Hi", "Body", "shop@gmail.com", ["orders@greenvalley.example"])
        with self.assertRaises(DemoAddressError):
            backend.send_messages([message])
        self.assertEqual(OutboxMessage.objects.get().status, "skipped")

    def test_purchase_order_pdf_download(self):
        p = self._low("MILK", self.fresh)
        r = ReorderRequest.objects.get(product=p)
        self.client.force_login(self.manager)
        resp = self.client.get(reverse("reorders:purchase_order_pdf", args=[r.pk]))
        self.assertEqual(resp["Content-Type"], "application/pdf")
        self.assertIn("attachment;", resp["Content-Disposition"])
        self.assertTrue(resp.content.startswith(b"%PDF"))
