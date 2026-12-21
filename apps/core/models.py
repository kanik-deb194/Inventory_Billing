from django.conf import settings
from django.db import models


class OutboxMessage(models.Model):
    """Email log: every email StockEase sends (or tries to send) is recorded here.

    Managers never see it; the site admin can read it on the Admin Page to find out why an
    email failed (wrong app password, blocked by the mail server, demo address...).
    """

    class Status(models.TextChoices):
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Not sent (demo address)"

    to = models.CharField(max_length=500)
    subject = models.CharField(max_length=255, blank=True)
    body = models.TextField()
    html = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices)
    error = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "email log entry"
        verbose_name_plural = "email log"

    def __str__(self):
        return f"Email to {self.to}: {self.subject or self.body[:40]}"


class Notification(models.Model):
    """One item in a user's notification bell (top right of every portal page)."""

    class Kind(models.TextChoices):
        INFO = "info", "Info"
        SUCCESS = "success", "Success"
        WARNING = "warning", "Warning"
        DANGER = "danger", "Alert"

    # The icon shown in the bell for each event (lucide icon names drawn in templates/partials/icon.html).
    class Topic(models.TextChoices):
        GENERAL = "general", "General"
        SIGNUP = "signup", "New sign-up"
        STOCK = "stock", "Stock"
        REORDER = "reorder", "Reorder"
        SALE = "sale", "Sale"
        ACCOUNT = "account", "Account"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.INFO)
    topic = models.CharField(max_length=10, choices=Topic.choices, default=Topic.GENERAL)
    title = models.CharField(max_length=140)
    body = models.CharField(max_length=300, blank=True)
    url = models.CharField(max_length=300, blank=True, help_text="Page opened when the notification is clicked.")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "read_at"], name="notif_user_unread_idx")]

    def __str__(self):
        return f"{self.title} → {self.user}"

    @property
    def is_unread(self):
        return self.read_at is None
