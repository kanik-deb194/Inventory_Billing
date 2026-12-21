from django.contrib import admin

from .models import ReorderRequest, SupplierNotification


@admin.register(ReorderRequest)
class ReorderRequestAdmin(admin.ModelAdmin):
    list_display = ("product", "supplier", "quantity", "status", "auto_created", "created_at", "notified_at")
    list_filter = ("status", "auto_created")
    search_fields = ("product__name", "supplier__name")


@admin.register(SupplierNotification)
class SupplierNotificationAdmin(admin.ModelAdmin):
    list_display = ("reorder", "supplier", "channel", "recipient", "delivered", "simulated", "sent_at")
    list_filter = ("channel", "delivered", "simulated")
