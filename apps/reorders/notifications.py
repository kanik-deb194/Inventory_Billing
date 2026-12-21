"""
Supplier notification for the auto-reorder: a real, personalised email to each supplier.

The email is addressed to the supplier's contact person, with the product, quantity, cost,
stock level, delivery date and a purchase-order PDF attached. Replies go to the shop's email
(SHOP_EMAIL). It is sent through the Gmail account in .env, in the background, so a sale is
never slowed down by the mail server.

A supplier without an email address can't be emailed: the request stays "Pending" and the
managers get a bell notification to call the supplier instead.
"""

import logging

from django.conf import settings
from django.template.loader import render_to_string
from django.utils import timezone

from django.urls import reverse

from apps.core.mail import DemoAddressError, friendly_email_error, run_in_background, send_branded_email
from apps.core.notify import notify_managers
from apps.core.pdf import purchase_order_context, purchase_order_pdf

from .models import ReorderRequest, SupplierNotification

logger = logging.getLogger("apps.reorders")


def build_context(reorder):
    supplier = reorder.supplier
    context = purchase_order_context(reorder)
    context.update({
        "reorder": reorder,
        "greeting_name": (supplier.contact_person or supplier.name) if supplier else "Supplier",
        "category": reorder.product.category.name if reorder.product.category_id else "",
        "CURRENCY": settings.CURRENCY,
    })
    return context


def build_subject(reorder, context):
    return (
        f"Purchase order {context['reference']} from {settings.SITE_NAME}: "
        f"{reorder.product.name} × {reorder.quantity}"
    )


def build_message(reorder):
    """Plain-text version (also what the Supplier notices page shows)."""
    return render_to_string("emails/reorder_request.txt", {
        "SITE_NAME": settings.SITE_NAME, "SHOP_ADDRESS": settings.SHOP_ADDRESS,
        "SHOP_PHONE": settings.SHOP_PHONE, "SHOP_EMAIL": settings.SHOP_EMAIL, **build_context(reorder),
    })


def _deliver(notification_pk, reorder_pk):
    """Runs in the background: actually send, then record the result."""
    notification = SupplierNotification.objects.select_related("reorder__product__category", "reorder__supplier").get(pk=notification_pk)
    reorder = notification.reorder
    context = build_context(reorder)
    error = ""
    try:
        pdf = purchase_order_pdf(reorder)
        sent = send_branded_email(
            to=notification.recipient,
            subject=notification.subject,
            template="reorder_request",
            context=context,
            attachments=[(f"{context['reference']}.pdf", pdf, "application/pdf")],
            reply_to=[settings.SHOP_EMAIL] if settings.SHOP_EMAIL else None,
        )
        ok = bool(sent)
        if not ok:
            error = "The mail server did not accept the email."
    except Exception as exc:  # wrong password, no internet, demo address...
        ok, error = False, friendly_email_error(exc)
        log = logger.warning if isinstance(exc, DemoAddressError) else logger.error
        log("Reorder %s: could not email %s: %s", reorder_pk, notification.recipient, exc)

    SupplierNotification.objects.filter(pk=notification_pk).update(delivered=ok, error=(error or "")[:500])
    url = reverse("reorders:reorder_detail", args=[reorder_pk])
    if ok:
        ReorderRequest.objects.filter(pk=reorder_pk, status=ReorderRequest.Status.PENDING).update(
            status=ReorderRequest.Status.SENT, notified_at=timezone.now(), updated_at=timezone.now()
        )
        logger.info("Supplier emailed about reorder %s.", reorder_pk)
        notify_managers(
            title=f"Auto-reorder: {reorder.product.name}",
            body=f"Purchase order {context['reference']} for {reorder.quantity} units was emailed to "
                 f"{reorder.supplier.name if reorder.supplier else 'the supplier'}.",
            url=url, topic="reorder", kind="success",
        )
    else:
        notify_managers(
            title=f"Couldn't email the supplier for {reorder.product.name}",
            body=error[:300], url=url, topic="reorder", kind="danger",
        )


def notify_supplier(reorder):
    """Queue the email to the product's supplier. Returns the SupplierNotification or None."""
    supplier = reorder.supplier
    url = reverse("reorders:reorder_detail", args=[reorder.pk])
    if supplier is None or not supplier.email:
        if supplier is None:
            body = "This product has no supplier. Add one to the product, then send the request."
        else:
            body = f"{supplier.name} has no email address. Call {supplier.phone or 'them'} to place the order."
        logger.warning("Reorder %s for %s: no supplier email, left as pending.", reorder.pk, reorder.product.name)
        notify_managers(
            title=f"Reorder {reorder.product.name}: contact the supplier yourself",
            body=body, url=url, topic="reorder", kind="warning",
        )
        return None

    context = build_context(reorder)
    notification = SupplierNotification.objects.create(
        reorder=reorder, supplier=supplier, recipient=supplier.email,
        subject=build_subject(reorder, context), message=build_message(reorder),
    )
    run_in_background(_deliver, notification.pk, reorder.pk)
    return notification
