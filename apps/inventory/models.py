from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Prefetch, Q
from django.utils import timezone

from apps.core.validators import phone_validator, validate_image_file, validate_plain_text


# Expiry rules. Change the numbers here to change them everywhere.
SHELF_LIFE_DAYS = 30      # stock expires this many days after it is listed or received
NEAR_EXPIRY_DAYS = 10     # "expires soon" starts this many days before the expiry date
NEAR_EXPIRY_PERCENT = 10  # discount on stock that expires soon


def default_expiry():
    """Expiry date for stock that arrives today."""
    return timezone.localdate() + timedelta(days=SHELF_LIFE_DAYS)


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

    def listed(self):
        """Leaves out products whose last stock expired. They come back when new stock arrives."""
        return self.exclude(quantity=0, expired_on__isnull=False)

    def with_batches(self):
        """Loads the deliveries in one query. Use it before showing expiry dates or sale prices in a list."""
        return self.prefetch_related(Prefetch("batches", queryset=StockBatch.objects.filter(quantity__gt=0)))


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
    # Set when the last stock expired, emptied when new stock arrives.
    expired_on = models.DateField(null=True, blank=True, editable=False)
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

    def save(self, *args, **kwargs):
        is_new = self._state.adding
        super().save(*args, **kwargs)
        if is_new and self.quantity:  # opening stock expires 30 days after the product is listed
            self.batches.create(quantity=self.quantity, expires_on=default_expiry())

    @property
    def is_low_stock(self):
        return self.quantity <= self.reorder_level

    @property
    def is_out_of_stock(self):
        return self.quantity == 0

    @property
    def is_expired(self):
        return self.quantity == 0 and self.expired_on is not None

    @property
    def fresh_batches(self):
        """Deliveries that can be sold, in the order they are sold: the earliest expiry date first."""
        return sorted((b for b in self.batches.all() if b.quantity and not b.is_expired), key=StockBatch.sale_order)

    @property
    def next_expiry(self):
        """The delivery that expires first, or None."""
        batches = self.fresh_batches
        return batches[0] if batches and batches[0].expires_on else None

    @property
    def later_expiry(self):
        """The first expiry date among the full-price deliveries, or None."""
        return next((b.expires_on for b in self.fresh_batches if not b.is_near_expiry), None)

    @property
    def near_expiry_units(self):
        return sum(b.quantity for b in self.fresh_batches if b.is_near_expiry)

    @property
    def near_expiry_price(self):
        """The price of units that expire soon."""
        price = self.price * (100 - NEAR_EXPIRY_PERCENT) / 100
        return max(price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), Decimal("0.01"))


class StockBatch(models.Model):
    """One delivery of a product with its own expiry date.

    The batches of a product always add up to Product.quantity. Only inventory/services.py changes them.
    """

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="batches")
    quantity = models.PositiveIntegerField(help_text="Units of this delivery that are still in stock.")
    received_on = models.DateField(default=timezone.localdate)
    # Empty = no expiry date (stock that was in the shop before expiry dates existed).
    expires_on = models.DateField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["expires_on", "id"]
        verbose_name_plural = "stock batches"

    def __str__(self):
        return f"{self.quantity} × {self.product.name}"

    def sale_order(self):
        return (self.expires_on is None, self.expires_on or self.received_on, self.pk)

    @property
    def days_left(self):
        return None if self.expires_on is None else (self.expires_on - timezone.localdate()).days

    @property
    def is_expired(self):
        """Stock can still be sold on the expiry date itself; it is expired from the next day."""
        return self.expires_on is not None and self.days_left < 0

    @property
    def is_near_expiry(self):
        return self.expires_on is not None and 0 <= self.days_left <= NEAR_EXPIRY_DAYS


class StockMovement(models.Model):
    """Every change to stock is recorded, so totals can always be explained."""

    class Reason(models.TextChoices):
        SALE = "sale", "Sale"
        RESTOCK = "restock", "Restock / delivery"
        REORDER_RECEIVED = "reorder", "Reorder received"
        ADJUSTMENT = "adjustment", "Correction"
        DAMAGED = "damaged", "Damaged or lost"
        INITIAL = "initial", "Opening stock"
        EXPIRED = "expired", "Expired"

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
