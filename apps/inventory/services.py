"""Stock changes in one place, always inside a database transaction."""

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Product, StockMovement


@transaction.atomic
def adjust_stock(product, change, reason, user=None, note=""):
    """Add (positive) or remove (negative) stock and record the movement.

    The row is locked while it changes, so two cashiers selling at the same moment
    can't push stock below zero. Saving the product fires the auto-reorder signal.
    """
    product = Product.objects.select_for_update().get(pk=product.pk)
    new_quantity = product.quantity + int(change)
    if new_quantity < 0:
        raise ValidationError(f"Not enough stock for {product.name}: only {product.quantity} left.")
    product.quantity = new_quantity
    product.save(update_fields=["quantity", "updated_at"])
    StockMovement.objects.create(
        product=product, change=change, quantity_after=new_quantity, reason=reason, user=user, note=note[:200]
    )
    return product
