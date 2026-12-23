from django.contrib import admin

from .models import Customer, Invoice, InvoiceItem, Voucher


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "email", "created_at")
    search_fields = ("name", "phone", "email")


@admin.register(Voucher)
class VoucherAdmin(admin.ModelAdmin):
    list_display = ("name", "percent", "is_active", "is_deleted")


class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 0
    readonly_fields = ("product", "product_name", "unit_price", "quantity", "line_total")
    can_delete = False


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("number", "customer", "cashier", "total", "created_at")
    list_filter = ("cashier",)
    search_fields = ("number", "customer__name", "customer__phone")
    date_hierarchy = "created_at"
    inlines = [InvoiceItemInline]
    readonly_fields = ("number", "customer", "cashier", "subtotal", "discount", "voucher", "voucher_percent",
                       "voucher_discount", "total", "created_at")

    def has_add_permission(self, request):
        return False  # invoices are made through the billing screen so stock stays correct
