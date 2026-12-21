"""
Supplier notification for the auto-reorder: a real email (or SMS) to each supplier.

* Email (supplier has an email address): a personalised HTML email addressed to the
  supplier's contact person, with the product, quantity, cost, stock level, delivery date and a
  purchase-order PDF attached. Replies go to the shop's email (SHOP_EMAIL).
* SMS (supplier only has a phone number): a short personalised text through Twilio.

Real sending needs EMAIL_HOST_USER / EMAIL_HOST_PASSWORD (and TWILIO_* for SMS) in .env.
Without them the message is kept in the dev inbox (/dev/inbox/) and marked "simulated".
Sending runs in the background so a sale is never slowed down by the mail server.
"""

import logging

from django.conf import settings
from django.template.loader import render_to_string
from django.utils import timezone

from apps.core.mail import run_in_background, send_branded_email
from apps.core.pdf import purchase_order_context, purchase_order_pdf
from apps.core.sms import send_sms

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


def build_sms(reorder, context):
    supplier = reorder.supplier
    return (
        f"Hello {context['greeting_name']}, {settings.SITE_NAME} orders {reorder.quantity} x "
        f"{reorder.product.name} (SKU {reorder.product.sku}) from {supplier.name}. "
        f"Ref {context['reference']}. Please deliver by {context['deliver_by']:%d %b}. "
        f"Call {settings.SHOP_PHONE} to confirm."
    )


def _deliver(notification_pk, reorder_pk):
    """Runs in the background: actually send, then record the result."""
    notification = SupplierNotification.objects.select_related("reorder__product__category", "reorder__supplier").get(pk=notification_pk)
    reorder = notification.reorder
    context = build_context(reorder)
    error = ""
    try:
        if notification.channel == SupplierNotification.Channel.EMAIL:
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
        else:
            ok, error = send_sms(notification.recipient, notification.message)
    except Exception as exc:  # wrong password, no internet, ...
        ok, error = False, str(exc)
        logger.error("Reorder %s: could not notify %s: %s", reorder_pk, notification.recipient, exc)

    simulated = (
        not settings.EMAIL_CONFIGURED if notification.channel == SupplierNotification.Channel.EMAIL
        else not settings.SMS_CONFIGURED
    )
    SupplierNotification.objects.filter(pk=notification_pk).update(
        delivered=ok and not simulated, simulated=simulated and ok, error=(error or "")[:500]
    )
    if ok:
        ReorderRequest.objects.filter(pk=reorder_pk, status=ReorderRequest.Status.PENDING).update(
            status=ReorderRequest.Status.SENT, notified_at=timezone.now(), updated_at=timezone.now()
        )
        logger.info("Supplier notified about reorder %s (%s).", reorder_pk, notification.channel)


def notify_supplier(reorder):
    """Queue the email / SMS to the product's supplier. Returns the SupplierNotification or None."""
    supplier = reorder.supplier
    if supplier is None or not (supplier.email or supplier.phone):
        logger.warning("Reorder %s for %s: no supplier contact, left as pending.", reorder.pk, reorder.product.name)
        return None

    context = build_context(reorder)
    if supplier.email:
        channel, recipient = SupplierNotification.Channel.EMAIL, supplier.email
        subject, message = build_subject(reorder, context), build_message(reorder)
    else:
        channel, recipient = SupplierNotification.Channel.SMS, supplier.phone
        try:
            from apps.core.phone import normalize_phone

            recipient = normalize_phone(supplier.phone)
        except Exception:
            recipient = supplier.phone
        subject, message = "", build_sms(reorder, context)

    notification = SupplierNotification.objects.create(
        reorder=reorder, supplier=supplier, channel=channel, recipient=recipient, subject=subject, message=message,
    )
    run_in_background(_deliver, notification.pk, reorder.pk)
    return notification
