"""
Excel export / import for every list in StockEase.

    /data/<kind>/export/     download the list as .xlsx (uses the same filters as the page)
    /data/<kind>/template/   empty import template with example rows
    /data/<kind>/import/     upload a filled .xlsx (POST)

Imports are all-or-nothing: if any row has a problem nothing is saved, and the page shows
which rows to fix. Each row goes through the model's own validation (full_clean).
"""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Sum
from django.http import Http404
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.decorators import staff_required
from apps.accounts.models import User

from . import excel

MANAGER = {User.Role.MANAGER}
STAFF = {User.Role.MANAGER, User.Role.CASHIER}


def _errors_text(exc):
    if hasattr(exc, "message_dict"):
        return "; ".join(f"{k.replace('_', ' ') if k != '__all__' else ''} {' '.join(v)}".strip() for k, v in exc.message_dict.items())
    if hasattr(exc, "messages"):
        return " ".join(exc.messages)
    return str(exc)


def _new(model, **fields):
    obj = model(**fields)
    obj.full_clean()
    obj.save()
    return obj


# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------
PRODUCT_COLUMNS = [
    ("SKU", 18, "text"), ("Name", 32, ""), ("Category", 18, ""), ("Supplier", 28, ""),
    ("Price", 12, "money"), ("Cost price", 12, "money"), ("Quantity", 11, "int"),
    ("Reorder level", 14, "int"), ("Reorder quantity", 16, "int"), ("Description", 40, ""),
]


def product_rows(request, low_only=False):
    from apps.inventory.filters import filter_products
    from apps.inventory.models import Product
    from apps.inventory.services import remove_expired_stock

    remove_expired_stock()

    qs = Product.objects.select_related("category", "supplier").order_by("name")
    if low_only:
        qs = qs.low_stock().order_by("quantity", "name")
    else:
        qs, _ = filter_products(qs, request.GET)
    for p in qs:
        yield [p.sku, p.name, p.category.name if p.category else "", p.supplier.name if p.supplier else "",
               p.price, p.cost_price, p.quantity, p.reorder_level, p.reorder_quantity, p.description]


def import_product(record, user):
    from apps.inventory.models import Category, Product, StockMovement, Supplier
    from apps.inventory.services import adjust_stock, remove_expired_stock

    sku = excel.as_text(record.get("SKU"), 40).upper()
    if not sku:
        raise ValueError("SKU is required.")
    remove_expired_stock(Product.objects.filter(sku__iexact=sku).values("pk"))
    product = Product.objects.filter(sku__iexact=sku).first()
    created = product is None
    product = product or Product(sku=sku)
    product.name = excel.as_text(record.get("Name"), 150) or product.name
    if not product.name:
        raise ValueError("Name is required.")
    category_name = excel.as_text(record.get("Category"), 80)
    if category_name:
        product.category = Category.objects.filter(name__iexact=category_name).first() or _new(Category, name=category_name)
    supplier_name = excel.as_text(record.get("Supplier"), 120)
    if supplier_name:
        product.supplier = Supplier.objects.filter(name__iexact=supplier_name).first() or _new(Supplier, name=supplier_name)
    price = excel.as_decimal(record.get("Price"), "Price", required=created)
    if price is not None:
        product.price = price
    cost = excel.as_decimal(record.get("Cost price"), "Cost price", required=False)
    if cost is not None:
        product.cost_price = cost
    product.reorder_level = excel.as_int(record.get("Reorder level"), "Reorder level", default=product.reorder_level if not created else 5)
    product.reorder_quantity = excel.as_int(record.get("Reorder quantity"), "Reorder quantity", default=product.reorder_quantity if not created else 20)
    description = excel.as_text(record.get("Description"), 1000)
    if description:
        product.description = description
    new_qty = excel.as_int(record.get("Quantity"), "Quantity", default=product.quantity if not created else 0)

    if created:
        product.quantity = new_qty
        product.full_clean()
        product.save()
        StockMovement.objects.create(product=product, change=new_qty, quantity_after=new_qty,
                                     reason=StockMovement.Reason.INITIAL, user=user, note="Excel import")
    else:
        product.full_clean(exclude=["quantity"])
        product.save()
        if new_qty != product.quantity:  # every stock change stays in the audit log
            adjust_stock(product, new_qty - product.quantity, StockMovement.Reason.ADJUSTMENT, user=user, note="Excel import")
    return created


# ---------------------------------------------------------------------------
# Suppliers / categories / customers
# ---------------------------------------------------------------------------
SUPPLIER_COLUMNS = [
    ("Name", 30, ""), ("Contact person", 22, ""), ("Phone", 18, "text"), ("Email", 30, ""), ("Address", 44, ""),
    ("Products", 10, "int"),
]


def supplier_rows(request):
    from apps.inventory.models import Supplier

    for s in Supplier.objects.annotate(n=Count("products")).order_by("name"):
        yield [s.name, s.contact_person, s.phone, s.email, s.address, s.n]


def import_supplier(record, user):
    from apps.inventory.models import Supplier

    name = excel.as_text(record.get("Name"), 120)
    if not name:
        raise ValueError("Name is required.")
    supplier = Supplier.objects.filter(name__iexact=name).first()
    created = supplier is None
    supplier = supplier or Supplier(name=name)
    for header, field, length in [("Contact person", "contact_person", 120), ("Email", "email", 254), ("Address", "address", 300)]:
        value = excel.as_text(record.get(header), length)
        if value or created:
            setattr(supplier, field, value)
    phone = excel.as_phone(record.get("Phone"))
    if phone or created:
        supplier.phone = phone
    supplier.email = supplier.email.lower()
    supplier.full_clean()
    supplier.save()
    return created


CATEGORY_COLUMNS = [("Name", 26, ""), ("Description", 60, ""), ("Products", 10, "int")]


def category_rows(request):
    from apps.inventory.models import Category

    for c in Category.objects.annotate(n=Count("products")).order_by("name"):
        yield [c.name, c.description, c.n]


def import_category(record, user):
    from apps.inventory.models import Category

    name = excel.as_text(record.get("Name"), 80)
    if not name:
        raise ValueError("Name is required.")
    category = Category.objects.filter(name__iexact=name).first()
    created = category is None
    category = category or Category(name=name)
    description = excel.as_text(record.get("Description"), 500)
    if description or created:
        category.description = description
    category.full_clean()
    category.save()
    return created


CUSTOMER_COLUMNS = [("Name", 28, ""), ("Phone", 18, "text"), ("Email", 30, ""), ("Invoices", 10, "int"),
                    ("Total spent", 14, "money"), ("Customer since", 16, "date")]


def customer_rows(request):
    from apps.billing.models import Customer

    q = (request.GET.get("q") or "").strip()[:100]
    qs = Customer.objects.annotate(n=Count("invoices"), spent=Sum("invoices__total")).order_by("name")
    if q:
        from django.db.models import Q

        qs = qs.filter(Q(name__icontains=q) | Q(phone__icontains=q))
    for c in qs:
        yield [c.name, c.phone, c.email, c.n, c.spent or 0, timezone.localtime(c.created_at).date()]


def import_customer(record, user):
    from apps.billing.models import Customer

    name = excel.as_text(record.get("Name"), 120)
    if not name:
        raise ValueError("Name is required.")
    phone = excel.as_phone(record.get("Phone"))
    customer = Customer.objects.filter(phone=phone).first() if phone else None
    created = customer is None
    customer = customer or Customer(phone=phone)
    customer.name = name
    email = excel.as_text(record.get("Email"), 254).lower()
    if email or created:
        customer.email = email
    customer.full_clean()
    customer.save()
    return created


# ---------------------------------------------------------------------------
# Export-only lists
# ---------------------------------------------------------------------------
INVOICE_COLUMNS = [("Invoice", 14, ""), ("Date", 18, "datetime"), ("Customer", 26, ""), ("Customer phone", 16, "text"),
                   ("Cashier", 20, ""), ("Items", 8, "int"), ("Subtotal", 12, "money"), ("Discount", 12, "money"),
                   ("Total", 12, "money"), ("Notes", 30, "")]


def invoice_rows(request):
    from apps.billing.filters import filter_invoices
    from apps.billing.models import Invoice

    qs = Invoice.objects.select_related("customer", "cashier")
    if not request.user.is_manager:
        qs = qs.filter(cashier=request.user)
    qs, _filters, _errors = filter_invoices(qs, request.GET)
    qs = qs.annotate(item_count=Sum("items__quantity")).order_by("-created_at", "-id")
    for inv in qs[:20000]:
        yield [inv.number, inv.created_at, inv.customer.name if inv.customer else "Walk-in",
               inv.customer.phone if inv.customer else "", inv.cashier.get_full_name() or inv.cashier.get_username(),
               inv.item_count or 0, inv.subtotal, inv.discount, inv.total, inv.notes]


REORDER_COLUMNS = [("Reference", 12, ""), ("Product", 30, ""), ("SKU", 16, "text"), ("Supplier", 28, ""),
                   ("Quantity", 10, "int"), ("Stock when created", 18, "int"), ("Status", 16, ""),
                   ("Automatic", 10, ""), ("Created", 18, "datetime"), ("Supplier notified", 18, "datetime"),
                   ("Closed", 18, "datetime")]


def reorder_rows(request):
    from apps.reorders.models import ReorderRequest

    qs = ReorderRequest.objects.select_related("product", "supplier")
    status = request.GET.get("status", "")
    if status in ReorderRequest.Status.values:
        qs = qs.filter(status=status)
    for r in qs:
        yield [f"PO-{r.pk:05d}", r.product.name, r.product.sku, r.supplier.name if r.supplier else "",
               r.quantity, r.stock_at_request, r.get_status_display(), r.auto_created, r.created_at,
               r.notified_at, r.closed_at]


SALES_COLUMNS = [("Date", 14, "date"), ("Invoices", 10, "int"), ("Revenue", 14, "money")]


def sales_rows(request):
    from datetime import timedelta

    from apps.billing.utils import parse_date
    from apps.reports import services

    today = timezone.localdate()
    date_from = parse_date(request.GET.get("date_from")) or today - timedelta(days=29)
    date_to = parse_date(request.GET.get("date_to")) or today
    if date_from > date_to:
        date_from, date_to = today - timedelta(days=29), today
    _invoices, _totals, chart = services.sales_history(date_from, date_to)
    for point in chart:
        yield [point["date"], point["count"], point["value"]]


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------
DATASETS = {
    "products": dict(title="Products", columns=PRODUCT_COLUMNS, rows=product_rows, export_roles=STAFF,
                     importer=import_product, import_roles=MANAGER, required=["SKU", "Name"], back="inventory:product_list",
                     examples=[["GRC-SUGAR-1KG", "Sugar 1kg", "Groceries", "Green Valley Foods Ltd", 140, 120, 50, 10, 40, "White sugar"],
                               ["BEV-LASSI-250", "Lassi 250ml", "Dairy", "Fresh Farm Dairy", 45, 35, 30, 8, 24, ""]],
                     notes=["Rows are matched by SKU: an existing SKU is updated, a new SKU creates a product.",
                            "Category and Supplier are matched by name; a new name creates it.",
                            "Price is required for new products. Quantity changes are saved in the stock history as 'Correction'."]),
    "low_stock": dict(title="Low stock", columns=PRODUCT_COLUMNS, rows=lambda r: product_rows(r, low_only=True),
                      export_roles=MANAGER),
    "suppliers": dict(title="Suppliers", columns=SUPPLIER_COLUMNS, rows=supplier_rows, export_roles=MANAGER,
                      importer=import_supplier, import_roles=MANAGER, required=["Name"], back="inventory:supplier_list",
                      examples=[["Bengal Spices Ltd", "Rumana Akter", "01711223344", "orders@bengalspices.com", "12 Chawkbazar, Dhaka"]],
                      notes=["Rows are matched by supplier name: an existing name is updated, a new one is created.",
                             "The Email is where automatic reorder emails are sent, so use a real address.",
                             "The Products column is ignored on import."]),
    "categories": dict(title="Categories", columns=CATEGORY_COLUMNS, rows=category_rows, export_roles=MANAGER,
                       importer=import_category, import_roles=MANAGER, required=["Name"], back="inventory:category_list",
                       examples=[["Frozen Food", "Ice cream, frozen snacks and meat."]],
                       notes=["Rows are matched by name. The Products column is ignored on import."]),
    "customers": dict(title="Customers", columns=CUSTOMER_COLUMNS, rows=customer_rows, export_roles=STAFF,
                      importer=import_customer, import_roles=STAFF, required=["Name"], back="billing:customer_list",
                      examples=[["Karim Mia", "01712000111", "karim@example.com"], ["Shila Rani", "01812000222", ""]],
                      notes=["Rows are matched by phone number: an existing phone is updated, otherwise a customer is created.",
                             "Format the Phone column as Text in Excel so the leading 0 is kept (the template already does).",
                             "Invoices, Total spent and Customer since are ignored on import."]),
    "invoices": dict(title="Invoices", columns=INVOICE_COLUMNS, rows=invoice_rows, export_roles=STAFF),
    "reorders": dict(title="Reorder requests", columns=REORDER_COLUMNS, rows=reorder_rows, export_roles=MANAGER),
    "sales": dict(title="Sales per day", columns=SALES_COLUMNS, rows=sales_rows, export_roles=MANAGER),
}


def _dataset(request, kind, roles_key):
    ds = DATASETS.get(kind)
    if ds is None or roles_key not in ds:
        raise Http404
    if request.user.role not in ds[roles_key]:
        raise PermissionDenied("You don't have permission to do this.")
    return ds


@staff_required
@require_GET
def export_data(request, kind):
    ds = _dataset(request, kind, "export_roles")
    return excel.export_response(ds["title"], kind.replace("_", "-"), ds["columns"], ds["rows"](request))


@staff_required
@require_GET
def import_template(request, kind):
    ds = _dataset(request, kind, "import_roles")
    columns = [c for c in ds["columns"] if c[0] not in {"Products", "Invoices", "Total spent", "Customer since"}]
    return excel.template_response(ds["title"], kind, columns, ds["examples"], ds["notes"])


@staff_required
@require_POST
def import_data(request, kind):
    ds = _dataset(request, kind, "import_roles")
    back = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(back, {request.get_host()}, request.is_secure()) or not back.startswith("/"):
        from django.urls import reverse

        back = reverse(ds["back"])
    try:
        rows = excel.read_sheet(request.FILES.get("file"), ds["columns"], ds["required"])
    except excel.SheetError as exc:
        messages.error(request, str(exc))
        return redirect(back)

    created = updated = 0
    errors = []
    with transaction.atomic():
        for number, record in rows:
            try:
                with transaction.atomic():
                    if ds["importer"](record, request.user):
                        created += 1
                    else:
                        updated += 1
            except (ValidationError, ValueError) as exc:
                errors.append(f"Row {number}: {_errors_text(exc)}")
        if errors:
            transaction.set_rollback(True)

    if errors:
        shown = errors[:6]
        more = f" …and {len(errors) - len(shown)} more." if len(errors) > len(shown) else ""
        messages.error(request, f"Nothing was imported. Fix these rows and try again: {' | '.join(shown)}{more}")
    else:
        messages.success(request, f"Import finished: {created} added, {updated} updated.")
    return redirect(back)


# Used by templates to know whether to show the import button.
def can_import(user, kind):
    ds = DATASETS.get(kind)
    return bool(ds and "import_roles" in ds and getattr(user, "role", None) in ds["import_roles"])


__all__ = ["DATASETS", "export_data", "import_template", "import_data", "can_import"]
