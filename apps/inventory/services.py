"""Stock changes in one place, always inside a database transaction."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import Product, StockBatch, StockMovement, default_expiry


@transaction.atomic
def adjust_stock(product, change, reason, user=None, note=""):
    """Add (positive) or remove (negative) stock and record the movement.

    The row is locked while it changes, so two cashiers selling at the same moment
    can't push stock below zero. Saving the product fires the auto-reorder signal.
    New stock expires 30 days from today. Removed stock comes from the delivery that expires first.
    """
    remove_expired_stock([product.pk])
    product = Product.objects.select_for_update().get(pk=product.pk)
    match_batches(product)
    old_quantity = product.quantity
    change = int(change)
    new_quantity = product.quantity + change
    if new_quantity < 0:
        raise ValidationError(f"Not enough stock for {product.name}: only {product.quantity} left.")
    if change > 0:
        add_to_batches(product, change, found=reason == StockMovement.Reason.ADJUSTMENT)
        product.expired_on = None
    else:
        take_from_batches(product, -change)
    product.quantity = new_quantity
    product.save(update_fields=["quantity", "expired_on", "updated_at"])
    StockMovement.objects.create(
        product=product, change=change, quantity_after=new_quantity, reason=reason, user=user, note=note[:200]
    )
    ring_if_sold_out(product, old_quantity)
    return product


# ---------------------------------------------------------------------------
# Deliveries (batches) and expiry dates. The product row must be locked by the caller.
# ---------------------------------------------------------------------------
def add_to_batches(product, units, found=False):
    """A delivery gets its own expiry date. Units found in a stock count join the newest delivery."""
    newest = product.batches.order_by("-received_on", "-pk").filter(quantity__gt=0).first() if found else None
    if newest:
        newest.quantity += units
        newest.save(update_fields=["quantity"])
    else:
        product.batches.create(quantity=units, expires_on=default_expiry())


def take_from_batches(product, units, near=None):
    """Remove units, the earliest expiry date first. Returns [(batch, units taken), ...].

    near=True takes only stock that expires soon, near=False only the other stock, None takes any.
    """
    taken = []
    for batch in sorted(product.batches.filter(quantity__gt=0), key=StockBatch.sale_order):
        if near is not None and batch.is_near_expiry != near:
            continue
        if units <= 0:
            break
        used = min(batch.quantity, units)
        batch.quantity -= used
        batch.save(update_fields=["quantity"])
        taken.append((batch, used))
        units -= used
    return taken


def match_batches(product):
    """Repair the batches if Product.quantity was changed somewhere else, e.g. on the Admin Page."""
    difference = product.quantity - (product.batches.aggregate(total=Sum("quantity"))["total"] or 0)
    if difference > 0:
        add_to_batches(product, difference)
        if product.expired_on:
            product.expired_on = None
            product.save(update_fields=["expired_on"])
    elif difference < 0:
        take_from_batches(product, -difference)


def remove_expired_stock(product_ids=None):
    """Take every expired unit out of stock. Pages that show or sell stock call this first.

    With nothing expired (almost always) this is one small query, so no scheduled job is needed.
    Saving the product fires the auto-reorder signal, so an expired product is ordered again.
    """
    expired = StockBatch.objects.filter(quantity__gt=0, expires_on__lt=timezone.localdate())
    if product_ids is not None:
        expired = expired.filter(product_id__in=product_ids)
    for pk in list(expired.order_by("product_id").values_list("product_id", flat=True).distinct()):
        _remove_expired(pk)


@transaction.atomic
def _remove_expired(product_pk):
    product = Product.objects.select_for_update().filter(pk=product_pk).first()
    if product is None:
        return
    match_batches(product)
    batches = [b for b in product.batches.filter(quantity__gt=0) if b.is_expired]
    if not batches:  # another request did it a moment ago
        return
    units = sum(b.quantity for b in batches)
    product.batches.filter(pk__in=[b.pk for b in batches]).update(quantity=0)
    product.quantity -= units
    if product.quantity == 0:
        product.expired_on = max(b.expires_on for b in batches)
    product.save(update_fields=["quantity", "expired_on", "updated_at"])
    StockMovement.objects.create(
        product=product, change=-units, quantity_after=product.quantity, reason=StockMovement.Reason.EXPIRED,
    )
    _tell_managers_expired(product, units)


def _tell_managers_expired(product, units):
    from django.urls import reverse

    from apps.core.notify import notify_managers

    name, pk, left = product.name, product.pk, product.quantity
    transaction.on_commit(lambda: notify_managers(
        title=f"{name} expired",
        body=f"{units} expired unit{'s' if units != 1 else ''} removed from stock. "
             + (f"{left} left to sell." if left else "The product is hidden until new stock arrives."),
        url=reverse("inventory:product_detail", args=[pk]), topic="stock", kind="danger",
    ))


def ring_if_sold_out(product, old_quantity):
    """The moment a product hits 0, everyone in the shop sees it in their bell (after the save commits)."""
    if not (old_quantity > 0 and product.quantity == 0):
        return
    from django.db import transaction
    from django.urls import reverse

    from apps.core.notify import notify_shop

    name, pk = product.name, product.pk
    transaction.on_commit(lambda: notify_shop(
        title=f"{name} is out of stock",
        body="It can't be sold until new stock arrives. A reorder request is sent to the supplier automatically.",
        url=reverse("inventory:product_detail", args=[pk]), topic="stock", kind="danger",
    ))
