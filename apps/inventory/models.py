from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q

from apps.core.validators import phone_validator, validate_image_file, validate_plain_text


class Category(models.Model):
    name = models.CharField(max_length=80, unique=True, validators=[validate_plain_text])
    description = models.TextField(blank=True, max_length=500, validators=[validate_plain_text])

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Supplier(models.Model):
    name = models.CharField(max_length=120, unique=True, validators=[validate_plain_text])
    contact_person = models.CharField(max_length=120, blank=True, validators=[validate_plain_text])
    phone = models.CharField(max_length=20, blank=True, validators=[phone_validator])
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True, max_length=300, validators=[validate_plain_text])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ProductQuerySet(models.QuerySet):
    def low_stock(self):
        return self.filter(quantity__lte=F("reorder_level"))

    def out_of_stock(self):
        return self.filter(quantity=0)


class Product(models.Model):
    name = models.CharField(max_length=150, validators=[validate_plain_text])
    sku = models.CharField("SKU", max_length=40, unique=True, help_text="Unique product code, e.g. RICE-5KG.")
    description = models.TextField(blank=True, max_length=1000, validators=[validate_plain_text])
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True, related_name="products")
    supplier = models.ForeignKey(Supplier, on_delete=models.SET_NULL, null=True, blank=True, related_name="products")
    price = models.DecimalField(
        "Selling price", max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    cost_price = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00"), validators=[MinValueValidator(Decimal("0.00"))]
    )
    quantity = models.PositiveIntegerField("Quantity in stock", default=0)
    reorder_level = models.PositiveIntegerField(
        default=10, help_text="When stock falls to this number, a reorder request is created automatically."
    )
    reorder_quantity = models.PositiveIntegerField(
        default=50, validators=[MinValueValidator(1)], help_text="How many units to ask the supplier for."
    )
    image = models.ImageField(upload_to="products/", blank=True, max_length=255, validators=[validate_image_file])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ProductQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(condition=Q(price__gt=0), name="product_price_positive"),
            models.CheckConstraint(condition=Q(cost_price__gte=0), name="product_cost_not_negative"),
        ]

    def __str__(self):
        return f"{self.name} ({self.sku})"

    @property
    def is_low_stock(self):
        return self.quantity <= self.reorder_level

    @property
    def is_out_of_stock(self):
        return self.quantity == 0


class StockMovement(models.Model):
    """Every change to stock is recorded, so totals can always be explained."""

    class Reason(models.TextChoices):
        SALE = "sale", "Sale"
        RESTOCK = "restock", "Restock / delivery"
        REORDER_RECEIVED = "reorder", "Reorder received"
        ADJUSTMENT = "adjustment", "Correction"
        DAMAGED = "damaged", "Damaged or lost"
        INITIAL = "initial", "Opening stock"

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="movements")
    change = models.IntegerField(help_text="Positive adds stock, negative removes it.")
    quantity_after = models.PositiveIntegerField()
    reason = models.CharField(max_length=12, choices=Reason.choices)
    note = models.CharField(max_length=200, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.product.name}: {self.change:+d}"
