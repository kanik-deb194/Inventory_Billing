from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from apps.core.validators import phone_validator, validate_image_file, validate_plain_text


class Customer(models.Model):
    name = models.CharField(max_length=120, validators=[validate_plain_text])
    phone = models.CharField(max_length=20, blank=True, validators=[phone_validator])
    email = models.EmailField(blank=True)
    photo = models.ImageField(upload_to="customers/", blank=True, max_length=255, validators=[validate_image_file])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            # The same phone number can't be saved for two customers (no repeated data).
            models.UniqueConstraint(fields=["phone"], condition=~Q(phone=""), name="unique_customer_phone"),
        ]

    def __str__(self):
        return f"{self.name} ({self.phone})" if self.phone else self.name

    @property
    def initials(self):
        parts = self.name.split()
        return "".join(p[0] for p in parts[:2]).upper() or "?"


class Voucher(models.Model):
    """A percentage discount a manager can give to a customer. Each customer can get each voucher once."""

    name = models.CharField(max_length=60, validators=[validate_plain_text])
    percent = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(100)])
    is_active = models.BooleanField(default=True, help_text="Untick to stop offering this voucher.")
    # A deleted voucher that is on old invoices stays in the database, hidden, so those invoices keep it.
    is_deleted = models.BooleanField(default=False, db_default=False, editable=False)

    class Meta:
        ordering = ["percent", "name"]
        constraints = [
            models.CheckConstraint(condition=Q(percent__gte=1, percent__lte=100), name="voucher_percent_1_to_100"),
            # A name can be used again once the old voucher is deleted.
            models.UniqueConstraint(fields=["name"], condition=Q(is_deleted=False), name="unique_voucher_name"),
        ]

    def __str__(self):
        return f"{self.name} ({self.percent}%)"

    def remove(self):
        """Delete the voucher, or only hide it when invoices use it."""
        try:
            self.delete()
        except models.ProtectedError:
            self.is_active, self.is_deleted = False, True
            self.save(update_fields=["is_active", "is_deleted"])


class Invoice(models.Model):
    number = models.CharField(max_length=20, unique=True, null=True, blank=True, editable=False)
    customer = models.ForeignKey(
        Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name="invoices",
        help_text="Empty means a walk-in customer.",
    )
    cashier = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="invoices")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    discount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00"), validators=[MinValueValidator(Decimal("0"))]
    )
    # The voucher (if any) and what it was worth at the moment of sale. "discount" above is the whole
    # discount: the amount typed by the staff member plus voucher_discount.
    voucher = models.ForeignKey(Voucher, on_delete=models.PROTECT, null=True, blank=True, related_name="invoices")
    voucher_percent = models.PositiveSmallIntegerField(null=True, blank=True)
    voucher_discount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00"), db_default=Decimal("0.00")
    )
    total = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    notes = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(discount__gte=0), name="invoice_discount_not_negative"),
            models.CheckConstraint(condition=Q(total__gte=0), name="invoice_total_not_negative"),
            # The database itself refuses the same voucher twice for one customer.
            models.UniqueConstraint(fields=["customer", "voucher"], name="unique_voucher_per_customer"),
        ]

    def __str__(self):
        return self.number or f"Invoice #{self.pk}"

    @property
    def manual_discount(self):
        """The typed discount only, without the voucher."""
        return self.discount - self.voucher_discount


class InvoiceItem(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="items")
    # Kept as SET_NULL so deleting a product never deletes sales history.
    product = models.ForeignKey(
        "inventory.Product", on_delete=models.SET_NULL, null=True, blank=True, related_name="invoice_items"
    )
    # Name and price at the moment of sale (prices change later; the invoice must not).
    product_name = models.CharField(max_length=150)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    line_total = models.DecimalField(max_digits=12, decimal_places=2)
    # Discount for stock that expired soon at the moment of sale. unit_price already includes it.
    expiry_percent = models.PositiveSmallIntegerField(default=0, db_default=0)

    class Meta:
        ordering = ["id"]
        constraints = [models.CheckConstraint(condition=Q(quantity__gte=1), name="invoice_item_quantity_positive")]

    def __str__(self):
        return f"{self.quantity} × {self.product_name}"
