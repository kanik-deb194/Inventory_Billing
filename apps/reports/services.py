"""Report queries. All aggregation happens in the database."""

from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Sum
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone

from apps.billing.models import Invoice, InvoiceItem
from apps.inventory.models import Product

ZERO = Decimal("0.00")
MONEY = DecimalField(max_digits=14, decimal_places=2)


def _aware(day, end=False):
    return datetime.combine(day, time.max if end else time.min, tzinfo=timezone.get_current_timezone())


def sales_history(date_from, date_to):
    invoices = Invoice.objects.filter(created_at__gte=_aware(date_from), created_at__lte=_aware(date_to, end=True))
    agg = invoices.aggregate(revenue=Coalesce(Sum("total"), ZERO, output_field=MONEY), count=Count("id"))
    totals = {
        "revenue": agg["revenue"],
        "count": agg["count"],
        "average": (agg["revenue"] / agg["count"]) if agg["count"] else ZERO,
    }

    per_day = {
        row["day"]: row
        for row in invoices.annotate(day=TruncDate("created_at", tzinfo=timezone.get_current_timezone()))
        .values("day").annotate(total=Sum("total"), n=Count("id")).order_by("day")
    }
    chart_data = []
    # Every day in the range, also days without sales (max 366 points).
    start = max(date_from, date_to - timedelta(days=365))
    day = start
    while day <= date_to:
        row = per_day.get(day) or {}
        chart_data.append({
            "date": day,
            "iso": day.isoformat(),
            "label": day.strftime("%d %b"),
            "value": float(row.get("total") or 0),
            "count": row.get("n") or 0,
        })
        day += timedelta(days=1)
    return invoices.select_related("customer", "cashier"), totals, chart_data


def stock_summary():
    value_expr = ExpressionWrapper(F("quantity") * F("cost_price"), output_field=MONEY)
    products = Product.objects.all()
    agg = products.aggregate(
        total_products=Count("id"),
        total_units=Coalesce(Sum("quantity"), 0),
        stock_value=Coalesce(Sum(value_expr), ZERO, output_field=MONEY),
    )
    summary = {
        **agg,
        "low_stock_count": products.low_stock().count(),
        "out_of_stock_count": products.out_of_stock().count(),
    }
    by_category = [
        {"name": row["category__name"], "products": row["n_products"], "units": row["n_units"], "value": row["stock_value"]}
        for row in products.values("category__name")
        .annotate(n_products=Count("id"), n_units=Coalesce(Sum("quantity"), 0),
                  stock_value=Coalesce(Sum(value_expr), ZERO, output_field=MONEY))
        .order_by("-stock_value")
    ]
    chart_data = [
        {"label": row["name"] or "Uncategorised", "value": float(row["value"]),
         "details": [["Products", str(row["products"])], ["Units in stock", f"{row['units']:,}"]]}
        for row in by_category
    ]
    return summary, by_category, chart_data


def best_sellers(period, limit=10):
    items = InvoiceItem.objects.all()
    if period != "all":
        items = items.filter(invoice__created_at__gte=timezone.now() - timedelta(days=int(period)))
    rows = list(
        items.values("product_name")
        .annotate(total_qty=Sum("quantity"), total_revenue=Sum("line_total"))
        .order_by("-total_qty", "-total_revenue")[:limit]
    )
    chart_data = [
        {"label": r["product_name"], "value": r["total_qty"], "unit": "units",
         "details": [["Revenue", f"{float(r['total_revenue'] or 0):,.2f}", True]]}
        for r in rows
    ]
    return rows, chart_data
