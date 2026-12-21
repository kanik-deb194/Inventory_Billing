from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import User


class CorePagesTests(TestCase):
    def test_home_for_visitors(self):
        resp = self.client.get(reverse("core:home"))
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Content-Security-Policy", resp.headers)

    def test_dashboards_load_on_empty_database(self):
        self.client.force_login(User.objects.create_user("m", password="x", role=User.Role.MANAGER))
        self.assertEqual(self.client.get(reverse("core:manager_dashboard")).status_code, 200)
        self.client.force_login(User.objects.create_user("c", password="x", role=User.Role.CASHIER))
        self.assertEqual(self.client.get(reverse("core:cashier_dashboard")).status_code, 200)

    @override_settings(DEBUG=False)
    def test_custom_404_page(self):
        resp = self.client.get("/this-page-does-not-exist/")
        self.assertEqual(resp.status_code, 404)
        self.assertContains(resp, "Page not found", status_code=404)


class ExcelAndPdfTests(TestCase):
    def setUp(self):
        from decimal import Decimal

        from apps.accounts.models import User
        from apps.inventory.models import Category, Product, Supplier

        self.manager = User.objects.create_user("boss", password="Pass-12345", role=User.Role.MANAGER)
        self.cashier = User.objects.create_user("cash", password="Pass-12345", role=User.Role.CASHIER)
        cat = Category.objects.create(name="Snacks")
        sup = Supplier.objects.create(name="Crunchy", email="c@crunchy.test")
        Product.objects.create(name="=HYPERLINK(\"x\")", sku="CHIPS", price=Decimal("30"), quantity=50,
                               category=cat, supplier=sup)

    def _xlsx(self, rows):
        from io import BytesIO

        from django.core.files.uploadedfile import SimpleUploadedFile
        from openpyxl import Workbook

        wb = Workbook()
        for row in rows:
            wb.active.append(row)
        buf = BytesIO()
        wb.save(buf)
        return SimpleUploadedFile("data.xlsx", buf.getvalue())

    def test_exports_are_real_xlsx_and_formula_safe(self):
        from io import BytesIO

        from openpyxl import load_workbook

        self.client.force_login(self.manager)
        for kind in ["products", "suppliers", "categories", "customers", "invoices", "reorders", "low_stock", "sales"]:
            resp = self.client.get(reverse("core:export_data", args=[kind]))
            self.assertEqual(resp.status_code, 200, kind)
            self.assertIn(".xlsx", resp["Content-Disposition"])
        resp = self.client.get(reverse("core:export_data", args=["products"]))
        ws = load_workbook(BytesIO(resp.content)).active
        self.assertEqual(ws["B5"].value, "'=HYPERLINK(\"x\")")    # written as text, never a formula
        self.assertEqual(ws["B5"].data_type, "s")

    def test_cashier_limits(self):
        self.client.force_login(self.cashier)
        self.assertEqual(self.client.get(reverse("core:export_data", args=["products"])).status_code, 200)
        self.assertEqual(self.client.get(reverse("core:export_data", args=["suppliers"])).status_code, 403)
        resp = self.client.post(reverse("core:import_data", args=["products"]), {"file": self._xlsx([["SKU", "Name"]])})
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(self.client.get(reverse("core:export_data", args=["nope"])).status_code, 404)

    def test_product_import_creates_updates_and_is_all_or_nothing(self):
        from apps.inventory.models import Product, StockMovement

        self.client.force_login(self.manager)
        good = self._xlsx([
            ["SKU", "Name", "Category", "Supplier", "Price", "Cost price", "Quantity", "Reorder level", "Reorder quantity"],
            ["chips", "Potato Chips", "Snacks", "Crunchy", 35, 25, 60, 10, 40],
            ["NEW-1", "New Thing", "Brand New Cat", "", "12.50", "", 7, "", ""],
        ])
        resp = self.client.post(reverse("core:import_data", args=["products"]), {"file": good, "next": "/inventory/products/"}, follow=True)
        self.assertContains(resp, "1 added, 1 updated")
        chips = Product.objects.get(sku="CHIPS")
        self.assertEqual((chips.name, chips.quantity, str(chips.price)), ("Potato Chips", 60, "35.00"))
        self.assertTrue(StockMovement.objects.filter(product=chips, change=10, note="Excel import").exists())
        self.assertTrue(Product.objects.filter(sku="NEW-1", category__name="Brand New Cat").exists())

        bad = self._xlsx([["SKU", "Name", "Price"], ["OK-1", "Fine", 10], ["BAD-1", "Broken", "abc"]])
        resp = self.client.post(reverse("core:import_data", args=["products"]), {"file": bad}, follow=True)
        self.assertContains(resp, "Nothing was imported")
        self.assertContains(resp, "Row 3")
        self.assertFalse(Product.objects.filter(sku="OK-1").exists())

    def test_customer_import_keeps_leading_zero_and_rejects_non_xlsx(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        from apps.billing.models import Customer

        self.client.force_login(self.cashier)
        file = self._xlsx([["Name", "Phone", "Email"], ["Karim", 1712000111, "k@example.com"]])
        self.client.post(reverse("core:import_data", args=["customers"]), {"file": file})
        self.assertEqual(Customer.objects.get(name="Karim").phone, "01712000111")
        fake = SimpleUploadedFile("evil.xlsx", b"=cmd|' /C calc'!A0")
        resp = self.client.post(reverse("core:import_data", args=["customers"]), {"file": fake}, follow=True)
        self.assertContains(resp, "real .xlsx")

    def test_templates_and_pdfs_download(self):
        self.client.force_login(self.manager)
        for kind in ["products", "suppliers", "categories", "customers"]:
            self.assertEqual(self.client.get(reverse("core:import_template", args=[kind])).status_code, 200)
        for name in ["reports:sales_history_pdf", "reports:stock_summary_pdf", "reports:best_sellers_pdf"]:
            resp = self.client.get(reverse(name))
            self.assertEqual(resp["Content-Type"], "application/pdf", name)
            self.assertTrue(resp.content.startswith(b"%PDF"), name)


class PublicPagesTests(TestCase):
    """Academic notice, Terms, Privacy and the Team page."""

    def test_every_page_has_the_academic_notice_and_legal_links(self):
        resp = self.client.get(reverse("core:home"))
        self.assertContains(resp, 'id="academic-notice"')
        self.assertContains(resp, "CSE 4165")
        self.assertContains(resp, "Web Programming")
        self.assertContains(resp, "United International University (UIU)")
        self.assertContains(resp, reverse("core:terms"))
        self.assertContains(resp, reverse("core:privacy"))
        self.assertContains(resp, reverse("core:team"))

    def test_terms_and_privacy_open_for_visitors_and_staff(self):
        for name in ("core:terms", "core:privacy"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        self.client.force_login(User.objects.create_user("c", password="x", role=User.Role.CASHIER))
        resp = self.client.get(reverse("core:privacy"))
        self.assertContains(resp, "Cashier navigation")  # stays inside the cashier portal

    def test_team_page_shows_every_member_with_photo_id_and_whatsapp(self):
        from django.contrib.staticfiles import finders

        from .team import MEMBERS

        resp = self.client.get(reverse("core:team"))
        self.assertEqual(len(MEMBERS), 4)
        for m in MEMBERS:
            self.assertContains(resp, m["name"])
            self.assertContains(resp, m["student_id"])
            self.assertContains(resp, m["whatsapp_url"])
            self.assertTrue(finders.find(m["photo"]), m["photo"])
        self.assertContains(resp, "https://wa.me/8801857682285")
        self.assertContains(resp, "https://wa.me/8801738433439")
        self.assertContains(resp, "https://wa.me/8801629926257")
        self.assertContains(resp, "https://wa.me/8801625003212")
        self.assertContains(resp, 'rel="noopener noreferrer"')

    def test_dev_inbox_is_gone(self):
        self.assertEqual(self.client.get("/dev/inbox/").status_code, 404)

    def test_bigger_taka_sign_font_is_bundled(self):
        from django.contrib.staticfiles import finders

        self.assertTrue(finders.find("fonts/StockTaka.ttf"))
        with open(finders.find("css/output.css"), encoding="utf-8") as fh:
            css = fh.read()
        self.assertIn("StockTaka", css)
        self.assertIn("U+09F3", css.upper())


class NotificationBellTests(TestCase):
    def setUp(self):
        from .notify import notify

        self.manager = User.objects.create_user("boss", password="x", role=User.Role.MANAGER)
        self.cashier = User.objects.create_user("cash", password="x", role=User.Role.CASHIER)
        self.admin = User.objects.create_superuser("rayhan", "r@x.com", "rayhan")
        self.n1 = notify(self.manager, title="Low stock", body="Rice", url=reverse("inventory:low_stock"), topic="stock", kind="warning")
        self.other = notify(self.cashier, title="Cashier only", url="/")
        from .models import Notification

        self.item = Notification.objects.get(user=self.manager)

    def test_bell_shows_in_both_portals_with_unread_count(self):
        self.client.force_login(self.manager)
        resp = self.client.get(reverse("core:manager_dashboard"))
        self.assertContains(resp, "data-bell")
        self.assertContains(resp, "Low stock")
        self.assertNotContains(resp, "Cashier only")
        self.client.force_login(self.cashier)
        resp = self.client.get(reverse("core:cashier_dashboard"))
        self.assertContains(resp, "data-bell")
        self.assertContains(resp, "Cashier only")

    def test_feed_json(self):
        self.client.force_login(self.manager)
        data = self.client.get(reverse("core:notification_feed")).json()
        self.assertEqual(data["unread"], 1)
        self.assertIn("Low stock", data["html"])
        self.assertEqual(self.client.get(reverse("core:notification_feed")).headers["Cache-Control"].count("no-cache"), 1)

    def test_open_marks_read_and_redirects(self):
        self.client.force_login(self.manager)
        resp = self.client.post(reverse("core:notification_open", args=[self.item.pk]))
        self.assertRedirects(resp, reverse("inventory:low_stock"))
        self.item.refresh_from_db()
        self.assertIsNotNone(self.item.read_at)
        self.assertEqual(self.client.get(reverse("core:notification_feed")).json()["unread"], 0)

    def test_open_needs_post_and_owner(self):
        self.client.force_login(self.cashier)
        self.assertEqual(self.client.get(reverse("core:notification_open", args=[self.item.pk])).status_code, 405)
        self.assertEqual(self.client.post(reverse("core:notification_open", args=[self.item.pk])).status_code, 404)

    def test_offsite_urls_are_never_followed(self):
        from .models import Notification

        evil = Notification.objects.create(user=self.manager, title="x", url="https://evil.example/")
        self.client.force_login(self.manager)
        resp = self.client.post(reverse("core:notification_open", args=[evil.pk]))
        self.assertRedirects(resp, reverse("core:notification_list"))

    def test_mark_all_and_clear(self):
        self.client.force_login(self.manager)
        resp = self.client.post(reverse("core:notification_mark_all"), HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(resp.json()["unread"], 0)
        page = self.client.get(reverse("core:notification_list"))
        self.assertContains(page, "all caught up")
        self.client.post(reverse("core:notification_clear"))
        self.assertFalse(self.manager.notifications.exists())
        self.assertTrue(self.cashier.notifications.exists())  # other people's are untouched

    def test_csrf_protected(self):
        client = self.client_class(enforce_csrf_checks=True)
        client.force_login(self.manager)
        self.assertEqual(client.post(reverse("core:notification_mark_all")).status_code, 403)

    def test_visitors_and_admin_have_no_bell(self):
        self.assertEqual(self.client.get(reverse("core:notification_list")).status_code, 302)
        self.assertNotContains(self.client.get(reverse("core:home")), "data-bell")
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("core:notification_list")).status_code, 403)

    def test_selling_the_last_item_rings_everyone(self):
        from decimal import Decimal

        from apps.billing.services import create_invoice
        from apps.inventory.models import Product

        p = Product.objects.create(name="Tea", sku="TEA", price=Decimal("10"), quantity=1, reorder_level=0)
        with self.captureOnCommitCallbacks(execute=True):
            create_invoice(cashier=self.cashier, items=[{"product_id": p.pk, "quantity": 1}])
        for user in (self.manager, self.cashier):
            self.assertTrue(user.notifications.filter(title="Tea is out of stock", kind="danger").exists())
        self.assertFalse(self.admin.notifications.exists())

    def test_password_change_notifies(self):
        self.cashier.set_password("Old-Pass-123"); self.cashier.save()
        self.client.force_login(self.cashier)
        self.client.post(reverse("accounts:password_change"), {
            "old_password": "Old-Pass-123", "new_password1": "New-Pass-456!", "new_password2": "New-Pass-456!",
        })
        self.assertTrue(self.cashier.notifications.filter(title="Your password was changed").exists())
