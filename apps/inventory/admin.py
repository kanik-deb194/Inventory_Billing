from django.contrib import admin

from .models import Category, Product, StockBatch, StockMovement, Supplier
from .services import match_batches


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    search_fields = ("name",)


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ("name", "contact_person", "phone", "email")
    search_fields = ("name", "email", "phone")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "sku", "category", "supplier", "price", "quantity", "reorder_level")
    list_filter = ("category", "supplier")
    search_fields = ("name", "sku")

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        match_batches(obj)  # keeps the deliveries equal to a quantity typed here


@admin.register(StockBatch)
class StockBatchAdmin(admin.ModelAdmin):
    list_display = ("product", "quantity", "received_on", "expires_on")
    list_filter = ("expires_on",)
    search_fields = ("product__name", "product__sku")
    readonly_fields = ("product", "quantity", "received_on")  # stock is changed with "Adjust stock"

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ("product", "change", "quantity_after", "reason", "user", "created_at")
    list_filter = ("reason",)
    readonly_fields = [f.name for f in StockMovement._meta.fields]
