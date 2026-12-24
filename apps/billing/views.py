import re

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.accounts.decorators import manager_required, staff_required
from apps.core import pdf
from apps.core.pdf import pdf_response
from apps.inventory.models import NEAR_EXPIRY_PERCENT, Product
from apps.inventory.services import remove_expired_stock

from .filters import filter_invoices
from .forms import CustomerForm, InvoiceForm, VoucherForm
from .models import Customer, Invoice, Voucher
from .services import create_invoice


def _visible_invoices(user):
    """Managers see every invoice; cashiers only see the invoices they made."""
    qs = Invoice.objects.select_related("customer", "cashier", "voucher")
    return qs if user.is_manager else qs.filter(cashier=user)


# ---------------------------------------------------------------------------
# Invoices
# ---------------------------------------------------------------------------
@staff_required
@require_http_methods(["GET", "POST"])
def invoice_create(request):
    form = InvoiceForm(request.POST or None)
    selected_customer = None  # None = walk-in customer
    selected_voucher = None
    if request.method == "POST":
        if form.is_valid():
            try:
                invoice = create_invoice(
                    cashier=request.user,
                    items=form.cleaned_items,
                    customer=form.cleaned_data["customer"],
                    discount=form.cleaned_data["discount"],
                    notes=form.cleaned_data["notes"],
                    voucher=form.cleaned_data["voucher"],
                )
            except ValidationError as exc:
                for msg in exc.messages:
                    form.add_error(None, msg)
            else:
                messages.success(request, f"Invoice {invoice.number} created. Total {invoice.total}.")
                return redirect("billing:invoice_detail", pk=invoice.pk)
        selected_customer = form.cleaned_data.get("customer")  # keep the choice when the page shows errors
        voucher = form.cleaned_data.get("voucher")
        if voucher and selected_customer and not selected_customer.invoices.filter(voucher=voucher).exists():
            selected_voucher = voucher
        messages.error(request, "The invoice was not saved. Please check the errors.")
    return render(request, "billing/invoice_create.html", {
        "form": form, "selected_customer": selected_customer, "selected_voucher": selected_voucher,
    })


@staff_required
def invoice_list(request):
    invoices, filters, errors = filter_invoices(_visible_invoices(request.user), request.GET)
    for err in errors:
        messages.error(request, err)
    context = dict(filters)
    if filters["q"] or filters["date_from"] or filters["date_to"]:
        context["search_total"] = invoices.aggregate(total=Sum("total"))["total"] or 0
    invoices = invoices.annotate(item_count=Sum("items__quantity")).order_by("-created_at", "-id")
    context["page_obj"] = Paginator(invoices, 15).get_page(request.GET.get("page"))
    return render(request, "billing/invoice_list.html", context)


@staff_required
def invoice_detail(request, pk):
    invoice = get_object_or_404(_visible_invoices(request.user).prefetch_related("items"), pk=pk)
    return render(request, "billing/invoice_detail.html", {"invoice": invoice})


@staff_required
def invoice_pdf(request, pk):
    """Download the invoice as a PDF made on the server (no browser print dialog)."""
    invoice = get_object_or_404(_visible_invoices(request.user).prefetch_related("items"), pk=pk)
    return pdf_response(pdf.invoice_pdf(invoice), f"{invoice.number or 'invoice'}.pdf")


@staff_required
@require_GET
def product_search(request):
    """JSON for the invoice builder: {"results": [{id, name, sku, price, stock, image, near_stock, near_price, near_percent,
    near_expires, later_expires}]}

    near_stock = how many of the units expire soon and cost near_price. The other units cost price.
    When a product has both, the invoice page lets the staff member choose which one to give.
    """
    q = (request.GET.get("q") or "").strip()[:100]
    results = []
    if q:
        remove_expired_stock()
        products = (
            Product.objects.listed().with_batches()
            .filter(Q(name__icontains=q) | Q(sku__icontains=q)).order_by("-quantity", "name")[:10]
        )
        for p in products:
            near, later = p.near_expiry_units, p.later_expiry
            try:
                image = p.image.url if p.image else ""
            except Exception:  # storage not reachable: the browser shows the placeholder
                image = ""
            results.append({
                "id": p.pk, "name": p.name, "sku": p.sku, "price": str(p.price), "stock": p.quantity, "image": image,
                "near_stock": near, "near_price": str(p.near_expiry_price),
                "near_percent": NEAR_EXPIRY_PERCENT,
                "near_expires": f"{p.next_expiry.expires_on:%d %b %Y}" if near else "",
                "later_expires": f"{later:%d %b %Y}" if later else "",
            })
    return JsonResponse({"results": results})


@staff_required
@require_GET
def customer_search(request):
    """JSON for the invoice builder: {"results": [{id, name, phone, initials}]}. Searches name and phone."""
    q = (request.GET.get("q") or "").strip()[:100]
    results = []
    if q:
        match = Q(name__icontains=q) | Q(phone__icontains=q)
        digits = re.sub(r"[\s+-]", "", q)
        if re.fullmatch(r"[0-9]+", digits):  # 01712345678 also finds a number saved as 01712-345678
            match |= Q(phone__regex=r"[ -]*".join(digits))
        results = [
            {"id": c.pk, "name": c.name, "phone": c.phone, "initials": c.initials}
            for c in Customer.objects.filter(match).order_by("name", "pk")[:10]
        ]
    return JsonResponse({"results": results})


@manager_required
@require_GET
def customer_vouchers(request, customer_pk):
    """JSON for the Voucher button: {"results": [{id, name, percent, used_on}]}. used_on = invoice number or ""."""
    customer = get_object_or_404(Customer, pk=customer_pk)
    used = dict(customer.invoices.filter(voucher__isnull=False).values_list("voucher_id", "number"))
    return JsonResponse({"results": [
        {"id": v.pk, "name": v.name, "percent": v.percent, "used_on": used.get(v.pk, "")}
        for v in Voucher.objects.filter(is_active=True, is_deleted=False)
    ]})


# ---------------------------------------------------------------------------
# Vouchers (managers only)
# ---------------------------------------------------------------------------
@manager_required
@require_http_methods(["GET", "POST"])
def voucher_list(request):
    """The voucher list with the "Create voucher" form."""
    form = VoucherForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            voucher = form.save()
            messages.success(request, f"Voucher “{voucher.name}” was created.")
            return redirect("billing:voucher_list")
        messages.error(request, "The voucher was not created. Please fix the errors below.")
    q = (request.GET.get("q") or "").strip()[:100]
    vouchers = list(
        Voucher.objects.filter(is_deleted=False).annotate(times_used=Count("invoices")).order_by("percent", "name")
    )
    for voucher in vouchers:  # every voucher is sent, so voucher-list.js can search again without a reload
        voucher.matches = _voucher_matches(voucher, q)
    return render(request, "billing/voucher_list.html", {
        "form": form, "vouchers": vouchers, "q": q, "any_match": any(v.matches for v in vouchers),
    })


def _voucher_matches(voucher, q):
    """Search by name, or by rate: "5%" is exactly 5%, "5" also finds 50%. Same rules as voucher-list.js."""
    if q.lower() in voucher.name.lower():
        return True
    rate = re.fullmatch(r"([0-9]+)\s*(%?)", q)
    if not rate:
        return False
    percent = str(voucher.percent)
    return percent == rate[1] if rate[2] else percent.startswith(rate[1])


@manager_required
@require_POST
def voucher_set_active(request, pk):
    voucher = get_object_or_404(Voucher, pk=pk, is_deleted=False)
    voucher.is_active = request.POST.get("active") == "1"
    voucher.save(update_fields=["is_active"])
    messages.success(request, f"Voucher “{voucher.name}” is now {'active' if voucher.is_active else 'inactive'}.")
    return redirect("billing:voucher_list")


@manager_required
@require_POST
def voucher_delete(request, pk):
    voucher = get_object_or_404(Voucher, pk=pk, is_deleted=False)
    voucher.remove()
    messages.success(request, f"Voucher “{voucher.name}” was deleted.")
    return redirect("billing:voucher_list")


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------
@staff_required
def customer_list(request):
    q = (request.GET.get("q") or "").strip()[:100]
    customers = Customer.objects.annotate(invoice_count=Count("invoices")).order_by("name")
    if q:
        customers = customers.filter(Q(name__icontains=q) | Q(phone__icontains=q))
    page_obj = Paginator(customers, 20).get_page(request.GET.get("page"))
    return render(request, "billing/customer_list.html", {"page_obj": page_obj, "q": q})


@staff_required
@require_http_methods(["GET", "POST"])
def customer_create(request):
    return _customer_form(request, None)


@staff_required
@require_http_methods(["GET", "POST"])
def customer_update(request, pk):
    return _customer_form(request, get_object_or_404(Customer, pk=pk))


def _customer_form(request, customer):
    form = CustomerForm(request.POST or None, request.FILES or None, instance=customer)
    if request.method == "POST":
        if form.is_valid():
            customer = form.save()
            messages.success(request, f"Customer “{customer.name}” was saved.")
            next_url = request.POST.get("next", "")
            if next_url and url_has_allowed_host_and_scheme(next_url, {request.get_host()}, request.is_secure()):
                return redirect(next_url)
            return redirect("billing:customer_list")
        messages.error(request, "Please fix the errors below.")
    return render(request, "billing/customer_form.html", {"form": form, "object": customer})
