from django.contrib import admin

from .models import OutboxMessage


@admin.register(OutboxMessage)
class OutboxMessageAdmin(admin.ModelAdmin):
    """Every email / SMS StockEase sent or tried to send (handy to see why one failed)."""

    list_display = ("created_at", "channel", "to", "subject", "status", "error")
    list_filter = ("channel", "status")
    search_fields = ("to", "subject", "body")
    readonly_fields = [f.name for f in OutboxMessage._meta.fields]

    def has_add_permission(self, request):
        return False
