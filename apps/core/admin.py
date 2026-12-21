from django.contrib import admin

from .models import Notification, OutboxMessage


@admin.register(OutboxMessage)
class OutboxMessageAdmin(admin.ModelAdmin):
    """Every email StockEase sent or tried to send (handy to see why one failed)."""

    list_display = ("created_at", "to", "subject", "status", "error")
    list_filter = ("status",)
    search_fields = ("to", "subject", "body")
    readonly_fields = [f.name for f in OutboxMessage._meta.fields]

    def has_add_permission(self, request):
        return False


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "topic", "kind", "title", "read_at")
    list_filter = ("topic", "kind")
    search_fields = ("title", "body", "user__username")
    raw_id_fields = ("user",)
