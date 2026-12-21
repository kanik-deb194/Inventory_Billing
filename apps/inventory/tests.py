from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User

from .models import Product, StockMovement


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
