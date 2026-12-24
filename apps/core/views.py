from datetime import date, timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, F, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.decorators import role_required, staff_required
from apps.accounts.models import User
from apps.billing.models import Invoice
from apps.inventory.models import NEAR_EXPIRY_DAYS, NEAR_EXPIRY_PERCENT, Product, StockBatch, Supplier
from apps.inventory.services import remove_expired_stock
from apps.reorders.models import ReorderRequest

from . import team
from .models import Notification


def home(request):
    """Landing page. Logged-in staff go straight to their own dashboard."""
    if request.user.is_authenticated:
        if request.user.is_site_admin:
            return redirect("admin:index")  # the site admin only uses the Admin Page
        if request.user.is_manager:
            return redirect("core:manager_dashboard")
        return redirect("core:cashier_dashboard")
    return render(request, "core/home.html", {"team_members": team.MEMBERS})


@role_required(User.Role.MANAGER)
def manager_dashboard(request):
    remove_expired_stock()
    today = timezone.localdate()
    today_invoices = Invoice.objects.filter(created_at__date=today)
    today_totals = today_invoices.aggregate(total=Sum("total"), count=Count("id"))

    low_stock = Product.objects.filter(quantity__lte=F("reorder_level")).select_related("supplier")
    stats = {
        "today_sales": today_totals["total"] or 0,
        "today_invoices": today_totals["count"] or 0,
        "total_products": Product.objects.listed().count(),
        "total_suppliers": Supplier.objects.count(),
        "low_stock_count": low_stock.count(),
        "pending_reorders": ReorderRequest.objects.open().count(),
    }
    near_expiry = StockBatch.objects.filter(
        quantity__gt=0, expires_on__gte=today, expires_on__lte=today + timedelta(days=NEAR_EXPIRY_DAYS))
    context = {
        "stats": stats,
        "near_expiry_count": near_expiry.order_by().values("product").distinct().count(),
        "near_expiry_days": NEAR_EXPIRY_DAYS,
        "near_expiry_percent": NEAR_EXPIRY_PERCENT,
        "recent_invoices": Invoice.objects.select_related("customer", "cashier")[:8],
        "low_stock_products": low_stock.order_by("quantity")[:6],
        "recent_reorders": ReorderRequest.objects.select_related("product", "supplier")[:6],
    }
    return render(request, "core/manager_dashboard.html", context)


@role_required(User.Role.CASHIER)
def cashier_dashboard(request):
    today = timezone.localdate()
    mine_today = Invoice.objects.filter(cashier=request.user, created_at__date=today)
    totals = mine_today.aggregate(total=Sum("total"), count=Count("id"))
    context = {
        "today_sales": totals["total"] or 0,
        "today_invoice_count": totals["count"] or 0,
        "my_recent_invoices": Invoice.objects.filter(
            cashier=request.user, created_at__gte=timezone.now() - timedelta(days=7)
        ).select_related("customer")[:10],
    }
    return render(request, "core/cashier_dashboard.html", context)


# ---------------------------------------------------------------------------
# Error pages (wired in config/urls.py, shown when DEBUG = False)
# ---------------------------------------------------------------------------
def error_400(request, exception=None):
    return render(request, "errors/400.html", status=400)


def error_403(request, exception=None):
    return render(request, "errors/403.html", status=403)


def error_404(request, exception=None):
    return render(request, "errors/404.html", status=404)


def error_500(request):
    # Rendered without context processors so it works even if the database is down.
    from django.http import HttpResponseServerError
    from django.template.loader import render_to_string

    return HttpResponseServerError(render_to_string("errors/500.html"))


def csrf_failure(request, reason=""):
    """Shown when a form is submitted without a valid CSRF token (fake form submission)."""
    from django.contrib import messages

    messages.error(request, "Your form expired or was not sent from this site. Please reload the page and try again.")
    return render(request, "errors/403.html", status=403)


# ---------------------------------------------------------------------------
# Public pages: Terms, Privacy, Team (open to everyone, logged in or not)
# ---------------------------------------------------------------------------
LEGAL_UPDATED = date(2026, 12, 21)


def terms(request):
    return render(request, "core/terms.html", {"updated": LEGAL_UPDATED, "course": team.COURSE})


def privacy(request):
    return render(request, "core/privacy.html", {"updated": LEGAL_UPDATED, "course": team.COURSE})


def team_page(request):
    return render(request, "core/team.html", {"members": team.MEMBERS, "course": team.COURSE})


# ---------------------------------------------------------------------------
# Notification bell (managers and cashiers)
# ---------------------------------------------------------------------------
BELL_SIZE = 8


def _my_notifications(request):
    return Notification.objects.filter(user=request.user)


def _safe_target(request, url, fallback):
    if url and url_has_allowed_host_and_scheme(url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return url
    return fallback


@staff_required
def notification_list(request):
    show = request.GET.get("show", "all")
    items = _my_notifications(request)
    unread_total = items.filter(read_at__isnull=True).count()
    if show == "unread":
        items = items.filter(read_at__isnull=True)
    page_obj = Paginator(items, 20).get_page(request.GET.get("page"))
    return render(request, "core/notifications.html", {
        "page_obj": page_obj, "show": show, "unread_total": unread_total,
    })


@never_cache
@staff_required
@require_GET
def notification_feed(request):
    """Polled by the bell (static/js/bell.js): unread count + the latest items as HTML."""
    items = list(_my_notifications(request)[:BELL_SIZE])
    unread = _my_notifications(request).filter(read_at__isnull=True).count()
    html = render_to_string("partials/bell_items.html", {"bell_items": items}, request=request)
    latest = items[0].pk if items else 0
    return JsonResponse({"unread": unread, "latest": latest, "html": html})


@staff_required
@require_POST
def notification_open(request, pk):
    """Clicking an item marks it read, then opens its page."""
    item = get_object_or_404(_my_notifications(request), pk=pk)
    if item.read_at is None:
        item.read_at = timezone.now()
        item.save(update_fields=["read_at"])
    fallback = reverse("core:notification_list")
    return redirect(_safe_target(request, item.url, fallback))


@staff_required
@require_POST
def notification_mark_all(request):
    count = _my_notifications(request).filter(read_at__isnull=True).update(read_at=timezone.now())
    if request.headers.get("x-requested-with") == "fetch":
        return JsonResponse({"ok": True, "updated": count, "unread": 0})
    if count:
        messages.success(request, f"{count} notification{'s' if count != 1 else ''} marked as read.")
    else:
        messages.info(request, "You're all caught up.")
    return redirect(_safe_target(request, request.POST.get("next"), reverse("core:notification_list")))


@staff_required
@require_POST
def notification_clear(request):
    count, _ = _my_notifications(request).filter(read_at__isnull=False).delete()
    messages.success(request, f"Removed {count} read notification{'s' if count != 1 else ''}." if count else "There were no read notifications to remove.")
    return redirect("core:notification_list")


def favicon(request):
    """Browsers ask for /favicon.ico directly; serve the StockEase logo icon."""
    from django.contrib.staticfiles import finders
    from django.http import FileResponse, Http404

    path = finders.find("images/favicon-stockease.ico")
    if not path:
        raise Http404
    response = FileResponse(open(path, "rb"), content_type="image/x-icon")
    response["Cache-Control"] = "public, max-age=86400"
    return response
