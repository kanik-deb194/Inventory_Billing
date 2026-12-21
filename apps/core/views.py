from datetime import timedelta

from django.db.models import Count, F, Sum
from django.shortcuts import redirect, render
from django.utils import timezone

from apps.accounts.decorators import role_required
from apps.accounts.models import User
from apps.billing.models import Invoice
from apps.inventory.models import Product, Supplier
from apps.reorders.models import ReorderRequest


def home(request):
    """Landing page. Logged-in staff go straight to their own dashboard."""
    if request.user.is_authenticated:
        if request.user.is_site_admin:
            return redirect("admin:index")  # the site admin only uses the Admin Page
        if request.user.is_manager:
            return redirect("core:manager_dashboard")
        return redirect("core:cashier_dashboard")
    return render(request, "core/home.html")


@role_required(User.Role.MANAGER)
def manager_dashboard(request):
    today = timezone.localdate()
    today_invoices = Invoice.objects.filter(created_at__date=today)
    today_totals = today_invoices.aggregate(total=Sum("total"), count=Count("id"))

    low_stock = Product.objects.filter(quantity__lte=F("reorder_level")).select_related("supplier")
    stats = {
        "today_sales": today_totals["total"] or 0,
        "today_invoices": today_totals["count"] or 0,
        "total_products": Product.objects.count(),
        "total_suppliers": Supplier.objects.count(),
        "low_stock_count": low_stock.count(),
        "pending_reorders": ReorderRequest.objects.open().count(),
    }
    context = {
        "stats": stats,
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
# Dev inbox: only when DEBUG is on AND no real email/SMS service is configured.
# ---------------------------------------------------------------------------
def dev_inbox(request):
    """Demo helper: emails and SMS that were NOT really sent because .env has no SMTP / SMS
    settings yet. Only available while DEBUG is on, so it never exists on a real server."""
    import base64
    import re

    from django.conf import settings
    from django.contrib.staticfiles import finders
    from django.http import Http404

    from .models import OutboxMessage

    if not settings.DEBUG or (settings.EMAIL_CONFIGURED and settings.SMS_CONFIGURED):
        raise Http404
    logo = ""
    path = finders.find("images/logo-mark-128.png")
    if path:
        with open(path, "rb") as fh:
            logo = "data:image/png;base64," + base64.b64encode(fh.read()).decode()
    inbox = []
    for msg in OutboxMessage.objects.filter(status=OutboxMessage.Status.DEV)[:30]:
        inbox.append({
            "msg": msg,
            "links": list(dict.fromkeys(re.findall(r"https?://[^\s<>\"']+", msg.body)))[:3],
            "preview": msg.html.replace("cid:stockease-logo", logo) if msg.html else "",
        })
    return render(request, "core/dev_inbox.html", {
        "inbox": inbox, "email_ready": settings.EMAIL_CONFIGURED, "sms_ready": settings.SMS_CONFIGURED,
    })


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
