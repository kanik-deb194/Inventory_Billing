"""Wow factor trigger: whenever a product is saved with low stock, a reorder request is created."""

from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.inventory.models import Product

from .services import maybe_create_reorder


@receiver(post_save, sender=Product, dispatch_uid="auto_reorder_on_low_stock")
def auto_reorder_on_low_stock(sender, instance, raw=False, **kwargs):
    if raw:  # loading fixtures
        return
    update_fields = kwargs.get("update_fields")
    if update_fields is not None and not {"quantity", "reorder_level"} & set(update_fields):
        return
    maybe_create_reorder(instance)
