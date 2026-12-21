"""Small helpers for billing."""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal


def money(value):
    """Round to 2 decimal places the way cash registers do."""
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def parse_date(value):
    """Parse YYYY-MM-DD from a query string. Returns None for empty or invalid input."""
    try:
        return date.fromisoformat((value or "").strip())
    except ValueError:
        return None


def format_invoice_number(pk):
    return f"INV-{pk:06d}"
