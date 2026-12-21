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
