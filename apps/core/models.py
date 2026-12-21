from django.db import models


class OutboxMessage(models.Model):
    """Every email and SMS the app sends (or tries to send) is recorded here.

    It doubles as the "dev inbox" (/dev/inbox/) when no real SMTP/SMS service is configured.
    """

    class Channel(models.TextChoices):
        EMAIL = "email", "Email"
        SMS = "sms", "SMS"

    class Status(models.TextChoices):
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        DEV = "dev", "Saved in dev inbox (not really sent)"

    channel = models.CharField(max_length=10, choices=Channel.choices)
    to = models.CharField(max_length=500)
    subject = models.CharField(max_length=255, blank=True)
    body = models.TextField()
    html = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices)
    error = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.get_channel_display()} to {self.to}: {self.subject or self.body[:40]}"
