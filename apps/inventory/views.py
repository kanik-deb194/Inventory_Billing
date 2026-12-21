from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Exists, OuterRef
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from apps.accounts.decorators import manager_required, staff_required

from .filters import filter_products
from .forms import CategoryForm, ProductForm, StockAdjustForm, SupplierForm
from .models import Category, Product, StockMovement, Supplier
from .services import adjust_stock


# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------
@staff_required
def product_list(request):
    products = Product.objects.select_related("category", "supplier")
    products, filters = filter_products(products, request.GET)
    page_obj = Paginator(products, 15).get_page(request.GET.get("page"))
    context = {"page_obj": page_obj, "categories": Category.objects.all(), **filters}
    return render(request, "inventory/product_list.html", context)


@staff_required
def product_detail(request, pk):
    product = get_object_or_404(Product.objects.select_related("category", "supplier"), pk=pk)
    context = {"product": product}
    if request.user.is_manager:
        context["reorder_requests"] = product.reorder_requests.all()[:10]
        context["movements"] = product.movements.select_related("user")[:10]
    return render(request, "inventory/product_detail.html", context)


@manager_required
@require_http_methods(["GET", "POST"])
def product_create(request):
    form = ProductForm(request.POST or None, request.FILES or None)
    if request.method == "POST":
        if form.is_valid():
            with transaction.atomic():
                product = form.save()
                if product.quantity:
                    StockMovement.objects.create(
                        product=product, change=product.quantity, quantity_after=product.quantity,
                        reason=StockMovement.Reason.INITIAL, user=request.user,
                    )
            messages.success(request, f"Product “{product.name}” was added.")
            return redirect("inventory:product_detail", pk=product.pk)
        messages.error(request, "Please fix the errors below.")
    return render(request, "inventory/product_form.html", {"form": form})


@manager_required
@require_http_methods(["GET", "POST"])
def product_update(request, pk):
    product = get_object_or_404(Product, pk=pk)
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, f"Product “{product.name}” was updated.")
            return redirect("inventory:product_detail", pk=product.pk)
        messages.error(request, "Please fix the errors below.")
    return render(request, "inventory/product_form.html", {"form": form, "object": product})


@manager_required
@require_http_methods(["GET", "POST"])
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == "POST":
        name = product.name
        product.delete()  # invoice lines keep the product name and price
        messages.success(request, f"Product “{name}” was deleted.")
        return redirect("inventory:product_list")
    return render(request, "inventory/product_confirm_delete.html", {"object": product})


@manager_required
@require_http_methods(["GET", "POST"])
def stock_adjust(request, pk):
    product = get_object_or_404(Product, pk=pk)
    form = StockAdjustForm(request.POST or None, product=product)
    if request.method == "POST":
        if form.is_valid():
            try:
                product = adjust_stock(
                    product, form.cleaned_data["change"], form.cleaned_data["reason"],
                    user=request.user, note=form.cleaned_data["note"],
                )
            except ValidationError as exc:
                form.add_error("change", exc)
            else:
                messages.success(request, f"Stock for “{product.name}” is now {product.quantity}.")
                return redirect("inventory:product_detail", pk=product.pk)
        messages.error(request, "Please fix the errors below.")
    return render(request, "inventory/stock_adjust_form.html", {"form": form, "product": product})


@manager_required
def low_stock(request):
    from apps.reorders.models import ReorderRequest

    open_reorder = ReorderRequest.objects.open().filter(product=OuterRef("pk"))
    products = (
        Product.objects.low_stock().select_related("supplier")
        .annotate(has_open_reorder=Exists(open_reorder)).order_by("quantity", "name")
    )
    return render(request, "inventory/low_stock_list.html", {"products": products})


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------
@manager_required
def category_list(request):
    categories = Category.objects.annotate(product_count=Count("products")).order_by("name")
    return render(request, "inventory/category_list.html", {"categories": categories})


@manager_required
@require_http_methods(["GET", "POST"])
def category_create(request):
    return _category_form(request, None)


@manager_required
@require_http_methods(["GET", "POST"])
def category_update(request, pk):
    return _category_form(request, get_object_or_404(Category, pk=pk))


def _category_form(request, category):
    form = CategoryForm(request.POST or None, instance=category)
    if request.method == "POST":
        if form.is_valid():
            category = form.save()
            messages.success(request, f"Category “{category.name}” was saved.")
            return redirect("inventory:category_list")
        messages.error(request, "Please fix the errors below.")
    return render(request, "inventory/category_form.html", {"form": form, "object": category})


# ---------------------------------------------------------------------------
# Suppliers
# ---------------------------------------------------------------------------
@manager_required
def supplier_list(request):
    suppliers = Supplier.objects.annotate(product_count=Count("products")).order_by("name")
    page_obj = Paginator(suppliers, 20).get_page(request.GET.get("page"))
    return render(request, "inventory/supplier_list.html", {"suppliers": page_obj, "page_obj": page_obj})


@manager_required
def supplier_detail(request, pk):
    supplier = get_object_or_404(Supplier, pk=pk)
    context = {
        "supplier": supplier,
        "products": supplier.products.all(),
        "reorder_requests": supplier.reorder_requests.select_related("product")[:10],
    }
    return render(request, "inventory/supplier_detail.html", context)


@manager_required
@require_http_methods(["GET", "POST"])
def supplier_create(request):
    return _supplier_form(request, None)


@manager_required
@require_http_methods(["GET", "POST"])
def supplier_update(request, pk):
    return _supplier_form(request, get_object_or_404(Supplier, pk=pk))


def _supplier_form(request, supplier):
    form = SupplierForm(request.POST or None, instance=supplier)
    if request.method == "POST":
        if form.is_valid():
            supplier = form.save()
            messages.success(request, f"Supplier “{supplier.name}” was saved.")
            return redirect("inventory:supplier_detail", pk=supplier.pk)
        messages.error(request, "Please fix the errors below.")
    return render(request, "inventory/supplier_form.html", {"form": form, "object": supplier})
