from django.db import models
from django.db.models import Q


class ReorderQuerySet(models.QuerySet):
    def open(self):
        """Requests still waiting for the supplier."""
        return self.filter(status__in=[ReorderRequest.Status.PENDING, ReorderRequest.Status.SENT])


class ReorderRequest(models.Model):
    """Wow factor: created automatically when a product's stock falls to its reorder level."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SENT = "sent", "Sent to supplier"
        RECEIVED = "received", "Received"
        CANCELLED = "cancelled", "Cancelled"

    product = models.ForeignKey("inventory.Product", on_delete=models.CASCADE, related_name="reorder_requests")
    supplier = models.ForeignKey(
        "inventory.Supplier", on_delete=models.SET_NULL, null=True, blank=True, related_name="reorder_requests"
    )
    quantity = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    auto_created = models.BooleanField(default=True)
    stock_at_request = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notified_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    objects = ReorderQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            # At most one open request per product, so the supplier never gets duplicates.
            models.UniqueConstraint(
                fields=["product"], condition=Q(status__in=["pending", "sent"]), name="one_open_reorder_per_product"
            ),
        ]

    def __str__(self):
        return f"Reorder {self.quantity} × {self.product.name} ({self.get_status_display()})"

    @property
    def is_open(self):
        return self.status in (self.Status.PENDING, self.Status.SENT)


class SupplierNotification(models.Model):
    """A record of every email / SMS sent to a supplier about a reorder."""

    class Channel(models.TextChoices):
        EMAIL = "email", "Email"
        SMS = "sms", "SMS"

    reorder = models.ForeignKey(ReorderRequest, on_delete=models.CASCADE, related_name="notifications")
    supplier = models.ForeignKey(
        "inventory.Supplier", on_delete=models.SET_NULL, null=True, blank=True, related_name="notifications"
    )
    channel = models.CharField(max_length=10, choices=Channel.choices)
    recipient = models.CharField(max_length=254)
    subject = models.CharField(max_length=255, blank=True)
    message = models.TextField()
    delivered = models.BooleanField(default=False, help_text="Accepted by the mail/SMS server.")
    simulated = models.BooleanField(default=False, help_text="Saved in the dev inbox because email/SMS isn't set up.")
    error = models.CharField(max_length=500, blank=True)
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-sent_at", "-id"]

    def __str__(self):
        return f"{self.get_channel_display()} to {self.recipient}"
