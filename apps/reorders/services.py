"""Auto-reorder rules. Nobody has to remember to restock."""

import logging

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.inventory.models import Product, StockMovement
from apps.inventory.services import adjust_stock, remove_expired_stock

from .models import ReorderRequest
from .notifications import notify_supplier

logger = logging.getLogger("apps.reorders")


def maybe_create_reorder(product):
    """Create a reorder request if the product is low and has no open request yet.

    The supplier is notified after the surrounding transaction commits, so a sale
    that fails never sends a message.
    """
    if product.quantity > product.reorder_level:
        return None
    if ReorderRequest.objects.open().filter(product=product).exists():
        return None
    try:
        with transaction.atomic():
            reorder = ReorderRequest.objects.create(
                product=product,
                supplier=product.supplier,
                quantity=max(product.reorder_quantity, product.reorder_level - product.quantity + 1),
                stock_at_request=product.quantity,
                auto_created=True,
            )
    except IntegrityError:  # another request was created at the same moment
        return None
    logger.info("Auto-reorder %s created for %s (stock %s).", reorder.pk, product.name, product.quantity)
    transaction.on_commit(lambda: _notify(reorder.pk))
    return reorder


def _notify(reorder_pk):
    reorder = ReorderRequest.objects.select_related("product", "supplier").filter(pk=reorder_pk).first()
    if reorder and reorder.status == ReorderRequest.Status.PENDING:
        notify_supplier(reorder)


def check_all_products():
    """Safety net used by the `check_low_stock` command. Returns the new requests."""
    created = []
    for product in Product.objects.low_stock().select_related("supplier"):
        reorder = maybe_create_reorder(product)
        if reorder:
            created.append(reorder)
    return created


def resend(reorder):
    if not reorder.is_open:
        raise ValueError("Only open requests can be sent again.")
    return notify_supplier(reorder)


@transaction.atomic
def mark_received(reorder, user=None):
    """Add the delivered quantity to stock and close the request. The delivery expires 30 days from today."""
    # Before closing the request: while it is open, removing expired stock can't create a second one.
    remove_expired_stock([reorder.product_id])
    reorder = ReorderRequest.objects.select_for_update().get(pk=reorder.pk)
    if not reorder.is_open:
        raise ValueError("This request is already closed.")
    reorder.status = ReorderRequest.Status.RECEIVED
    reorder.closed_at = timezone.now()
    reorder.save(update_fields=["status", "closed_at", "updated_at"])
    adjust_stock(
        reorder.product, reorder.quantity, StockMovement.Reason.REORDER_RECEIVED,
        user=user, note=f"REORDER-{reorder.pk:05d}",
    )
    return reorder


@transaction.atomic
def mark_cancelled(reorder):
    reorder = ReorderRequest.objects.select_for_update().get(pk=reorder.pk)
    if not reorder.is_open:
        raise ValueError("This request is already closed.")
    reorder.status = ReorderRequest.Status.CANCELLED
    reorder.closed_at = timezone.now()
    reorder.save(update_fields=["status", "closed_at", "updated_at"])
    return reorder
