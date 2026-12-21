"""Invoice search by customer, invoice number or date (ORM only: safe from SQL injection)."""

from datetime import datetime, time

from django.db.models import Q
from django.utils import timezone

from .utils import parse_date


def filter_invoices(queryset, params):
    q = (params.get("q") or "").strip()[:100]
    date_from = parse_date(params.get("date_from"))
    date_to = parse_date(params.get("date_to"))
    errors = []

    if date_from and date_to and date_from > date_to:
        errors.append("The 'From' date must be before the 'To' date.")
        date_from = date_to = None
    if (params.get("date_from") and not date_from and not errors) or (params.get("date_to") and not date_to and not errors):
        errors.append("Please enter dates as YYYY-MM-DD.")

    if q:
        queryset = queryset.filter(
            Q(number__icontains=q) | Q(customer__name__icontains=q) | Q(customer__phone__icontains=q)
        )
    tz = timezone.get_current_timezone()
    if date_from:
        queryset = queryset.filter(created_at__gte=datetime.combine(date_from, time.min, tzinfo=tz))
    if date_to:
        queryset = queryset.filter(created_at__lte=datetime.combine(date_to, time.max, tzinfo=tz))

    context = {
        "q": q,
        "date_from": date_from.isoformat() if date_from else "",
        "date_to": date_to.isoformat() if date_to else "",
    }
    return queryset, context, errors
