"""
Invoice creation: add up the total and reduce stock automatically, in ONE transaction.

If anything fails (not enough stock, a product was deleted, a bad discount), nothing is saved:
no half-made invoice and no stock change.
"""

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.inventory.models import Product, StockMovement
from apps.inventory.services import ring_if_sold_out

from .models import Invoice, InvoiceItem
from .utils import format_invoice_number, money


@transaction.atomic
def create_invoice(*, cashier, items, customer=None, discount=0, notes=""):
    """
    items: list of {"product_id": int, "quantity": int} (already merged and type-checked by the form).
    Prices and stock are read from the database here; nothing from the browser is trusted.
    """
    if not items:
        raise ValidationError("Add at least one product to the invoice.")

    ids = [item["product_id"] for item in items]
    # Lock the product rows so two sales can't sell the same last item.
    products = {p.pk: p for p in Product.objects.select_for_update().filter(pk__in=ids)}

    errors = []
    for item in items:
        product = products.get(item["product_id"])
        if product is None:
            errors.append("One of the products no longer exists. Please remove it and try again.")
        elif item["quantity"] > product.quantity:
            errors.append(f"Not enough stock for {product.name}: only {product.quantity} left.")
    if errors:
        raise ValidationError(errors)

    subtotal = money(sum(products[i["product_id"]].price * i["quantity"] for i in items))
    discount = money(discount or 0)
    if discount > subtotal:
        raise ValidationError("The discount can't be more than the subtotal.")

    invoice = Invoice.objects.create(
        customer=customer, cashier=cashier, subtotal=subtotal, discount=discount,
        total=subtotal - discount, notes=notes,
    )
    invoice.number = format_invoice_number(invoice.pk)
    invoice.save(update_fields=["number"])

    for item in items:
        product = products[item["product_id"]]
        qty = item["quantity"]
        InvoiceItem.objects.create(
            invoice=invoice, product=product, product_name=product.name,
            unit_price=product.price, quantity=qty, line_total=money(product.price * qty),
        )
        old_quantity = product.quantity
        product.quantity -= qty
        product.save(update_fields=["quantity", "updated_at"])  # fires the auto-reorder signal
        ring_if_sold_out(product, old_quantity)
        StockMovement.objects.create(
            product=product, change=-qty, quantity_after=product.quantity,
            reason=StockMovement.Reason.SALE, user=cashier, note=invoice.number,
        )
    return invoice
