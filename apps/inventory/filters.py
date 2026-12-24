"""Search / filter helpers for the product list. The ORM escapes every value (no SQL injection)."""

from django.db.models import F, Q


def filter_products(queryset, params):
    queryset = queryset.listed()  # expired products are not in the product list
    q = (params.get("q") or "").strip()[:100]
    category = (params.get("category") or "").strip()
    stock = (params.get("stock") or "").strip()

    if q:
        queryset = queryset.filter(Q(name__icontains=q) | Q(sku__icontains=q))
    if category.isdigit():
        queryset = queryset.filter(category_id=int(category))
    else:
        category = ""
    if stock == "low":
        queryset = queryset.filter(quantity__lte=F("reorder_level"))
    elif stock == "out":
        queryset = queryset.filter(quantity=0)
    else:
        stock = ""
    return queryset, {"q": q, "selected_category": category, "stock_filter": stock}
