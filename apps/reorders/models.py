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
    """A record of every email sent to a supplier about a reorder."""

    reorder = models.ForeignKey(ReorderRequest, on_delete=models.CASCADE, related_name="notifications")
    supplier = models.ForeignKey(
        "inventory.Supplier", on_delete=models.SET_NULL, null=True, blank=True, related_name="notifications"
    )
    recipient = models.CharField(max_length=254)
    subject = models.CharField(max_length=255, blank=True)
    message = models.TextField()
    delivered = models.BooleanField(default=False, help_text="Accepted by the mail server.")
    error = models.CharField(max_length=500, blank=True)
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-sent_at", "-id"]

    def __str__(self):
        return f"Email to {self.recipient}"
