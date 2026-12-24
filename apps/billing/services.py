"""
Invoice creation: add up the total and reduce stock automatically, in ONE transaction.

If anything fails (not enough stock, a product was deleted, a bad discount), nothing is saved:
no half-made invoice and no stock change.
"""

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.inventory.models import NEAR_EXPIRY_PERCENT, Product, StockMovement
from apps.inventory.services import match_batches, remove_expired_stock, ring_if_sold_out, take_from_batches

from .models import Customer, Invoice, InvoiceItem
from .utils import format_invoice_number, money


@transaction.atomic
def create_invoice(*, cashier, items, customer=None, discount=0, notes="", voucher=None):
    """
    items: list of {"product_id": int, "quantity": int, "kind": "near" | "later" | ""} (already merged and
    type-checked by the form). kind is the stock the customer chose: "near" = expires soon, discounted;
    "later" = later expiry date, full price; "" or missing = no choice made, the earliest date goes first.
    Prices and stock are read from the database here; nothing from the browser is trusted.
    voucher: takes its percentage off what is left after `discount`. Managers only, once per customer.
    One product can become two invoice lines: the discounted units and the full-price units.
    """
    if not items:
        raise ValidationError("Add at least one product to the invoice.")

    if voucher:
        if not cashier.is_manager:
            raise ValidationError("Only a manager can apply a voucher.")
        if customer is None:
            raise ValidationError("Choose a saved customer before applying a voucher.")
        # Lock the customer so two invoices saved at the same moment can't both use the voucher.
        Customer.objects.select_for_update().get(pk=customer.pk)
        if Invoice.objects.filter(customer=customer, voucher=voucher).exists():
            raise ValidationError(f"{customer.name} has already used the {voucher.name} voucher. Choose another one.")

    ids = [item["product_id"] for item in items]
    remove_expired_stock(ids)
    # Lock the product rows so two sales can't sell the same last item.
    products = {p.pk: p for p in Product.objects.select_for_update().filter(pk__in=ids)}

    errors = []
    wanted = {}  # product_id -> {"near": units, "later": units, "": units}
    for item in items:
        by_kind = wanted.setdefault(item["product_id"], {"near": 0, "later": 0, "": 0})
        by_kind[item.get("kind") or ""] += item["quantity"]
    for product_id, by_kind in wanted.items():
        product = products.get(product_id)
        if product is None:
            errors.append("One of the products no longer exists. Please remove it and try again.")
            continue
        match_batches(product)
        near_left = product.near_expiry_units
        later_left = product.quantity - near_left
        if sum(by_kind.values()) > product.quantity:
            errors.append(f"Not enough stock for {product.name}: only {product.quantity} left.")
        elif by_kind["near"] > near_left:
            errors.append(f"Only {near_left} near-expiry {product.name} left. Remove it and choose again.")
        elif by_kind["later"] > later_left:
            errors.append(f"Only {later_left} {product.name} with a later expiry date left. Remove it and choose again.")
    if errors:
        raise ValidationError(errors)

    lines = []  # (product, quantity, unit price, expiry discount %)
    for item in sorted(items, key=lambda i: not i.get("kind")):  # chosen stock first, then the rest
        product = products[item["product_id"]]
        only = {"near": True, "later": False}.get(item.get("kind"))
        taken = take_from_batches(product, item["quantity"], near=only)
        near = sum(units for batch, units in taken if batch.is_near_expiry)
        if near:
            lines.append((product, near, product.near_expiry_price, NEAR_EXPIRY_PERCENT))
        if item["quantity"] > near:
            lines.append((product, item["quantity"] - near, product.price, 0))

    subtotal = money(sum(price * qty for _, qty, price, _ in lines))
    discount = money(discount or 0)
    if discount > subtotal:
        raise ValidationError("The discount can't be more than the subtotal.")

    voucher_discount = money((subtotal - discount) * voucher.percent / 100) if voucher else money(0)
    discount += voucher_discount

    invoice = Invoice.objects.create(
        customer=customer, cashier=cashier, subtotal=subtotal, discount=discount,
        voucher=voucher, voucher_percent=voucher.percent if voucher else None, voucher_discount=voucher_discount,
        total=subtotal - discount, notes=notes,
    )
    invoice.number = format_invoice_number(invoice.pk)
    invoice.save(update_fields=["number"])

    for product, qty, price, percent in lines:
        InvoiceItem.objects.create(
            invoice=invoice, product=product, product_name=product.name,
            unit_price=price, quantity=qty, line_total=money(price * qty), expiry_percent=percent,
        )
    for product_id, by_kind in wanted.items():
        product, qty = products[product_id], sum(by_kind.values())
        old_quantity = product.quantity
        product.quantity -= qty
        product.save(update_fields=["quantity", "updated_at"])  # fires the auto-reorder signal
        ring_if_sold_out(product, old_quantity)
        StockMovement.objects.create(
            product=product, change=-qty, quantity_after=product.quantity,
            reason=StockMovement.Reason.SALE, user=cashier, note=invoice.number,
        )
    return invoice
