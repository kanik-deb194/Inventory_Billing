from datetime import timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils import timezone

from apps.accounts.decorators import manager_required
from apps.billing.utils import parse_date
from apps.core import pdf
from apps.inventory.models import Product
from apps.inventory.services import remove_expired_stock

from . import services


def _date_range(request, warn=True):
    today = timezone.localdate()
    date_from = parse_date(request.GET.get("date_from")) or today - timedelta(days=29)
    date_to = parse_date(request.GET.get("date_to")) or today
    if date_from > date_to:
        if warn:
            messages.error(request, "The 'From' date must be before the 'To' date. Showing the last 30 days.")
        date_from, date_to = today - timedelta(days=29), today
    return date_from, date_to


@manager_required
def sales_history(request):
    date_from, date_to = _date_range(request)
    invoices, totals, chart_data = services.sales_history(date_from, date_to)
    context = {
        "page_obj": Paginator(invoices, 15).get_page(request.GET.get("page")),
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
        "totals": totals,
        "chart_data": [{k: v for k, v in point.items() if k != "date"} for point in chart_data],
    }
    return render(request, "reports/sales_history.html", context)


@manager_required
def sales_history_pdf(request):
    date_from, date_to = _date_range(request, warn=False)
    invoices, totals, chart_data = services.sales_history(date_from, date_to)
    data = pdf.sales_report_pdf(date_from, date_to, invoices.order_by("-created_at"), totals, chart_data)
    return pdf.pdf_response(data, f"sales-report-{date_from}-to-{date_to}.pdf")


@manager_required
def stock_summary(request):
    remove_expired_stock()
    summary, by_category, chart_data = services.stock_summary()
    return render(
        request, "reports/stock_summary.html",
        {"summary": summary, "by_category": by_category, "chart_data": chart_data},
    )


@manager_required
def stock_summary_pdf(request):
    remove_expired_stock()
    summary, by_category, _chart = services.stock_summary()
    low = Product.objects.low_stock().select_related("supplier").order_by("quantity", "name")
    return pdf.pdf_response(pdf.stock_summary_pdf(summary, by_category, low), f"stock-summary-{timezone.localdate()}.pdf")


PERIOD_LABELS = {"7": "Last 7 days", "30": "Last 30 days", "90": "Last 90 days", "all": "All time"}


def _period(request):
    period = request.GET.get("period", "30")
    return period if period in PERIOD_LABELS else "30"


@manager_required
def best_sellers(request):
    period = _period(request)
    items, chart_data = services.best_sellers(period)
    return render(request, "reports/best_sellers.html", {"items": items, "period": period, "chart_data": chart_data})


@manager_required
def best_sellers_pdf(request):
    period = _period(request)
    items, _chart = services.best_sellers(period)
    return pdf.pdf_response(pdf.best_sellers_pdf(items, PERIOD_LABELS[period]), f"best-sellers-{period}.pdf")
