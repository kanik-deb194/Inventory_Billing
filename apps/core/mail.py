"""
Email helpers.

* LoggingSMTPBackend: real SMTP (the Gmail account in .env) + a record in the email log
  (OutboxMessage, visible on the Admin Page). Demo addresses (.example, .local, ...) are never
  sent to, so the demo suppliers and users don't cause bounces.
* NotConfiguredBackend: used when .env has no EMAIL_HOST_USER / EMAIL_HOST_PASSWORD. Nothing is
  sent; the error explains what to add to .env.
* send_branded_email(): renders emails/<name>.html + .txt with the StockEase logo inline.
* friendly_email_error(): turns SMTP errors into a sentence people understand.
* run_in_background(): sends without making the user wait for the mail server.
"""

import logging
import smtplib
import socket
import threading
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart

import django
from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.mail import EmailMultiAlternatives
from django.core.mail.backends.base import BaseEmailBackend
from django.core.mail.backends.smtp import EmailBackend as SMTPBackend
from django.db import close_old_connections
from django.template.loader import render_to_string

logger = logging.getLogger("apps.mail")

# Reserved for examples and testing (RFC 2606 / 6761): these can never receive email.
DEMO_DOMAIN_SUFFIXES = (".example", ".test", ".invalid", ".local", ".localhost")
DEMO_DOMAINS = {"example.com", "example.org", "example.net", "localhost"}


class EmailNotConfigured(Exception):
    """.env has no Gmail address / app password."""


class DemoAddressError(Exception):
    """The recipient is a made-up demo address that can't receive email."""


def is_demo_address(address):
    domain = (address or "").rsplit("@", 1)[-1].strip().strip(">").lower()
    return domain in DEMO_DOMAINS or domain.endswith(DEMO_DOMAIN_SUFFIXES)


def friendly_email_error(exc):
    """A short, human explanation of why an email could not be sent."""
    if isinstance(exc, EmailNotConfigured):
        return "Email is not set up on this server yet (EMAIL_HOST_USER and EMAIL_HOST_PASSWORD in .env)."
    if isinstance(exc, DemoAddressError):
        return str(exc)
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return (
            "The mail server refused the login. Check the Gmail address and the 16-letter app password in .env. "
            "Some school or work Google accounts don't allow app passwords; then use a personal Gmail."
        )
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return "The mail server refused this email address. Check that it is typed correctly."
    if isinstance(exc, smtplib.SMTPSenderRefused):
        return "The mail server refused the sender address. DEFAULT_FROM_EMAIL must be the same Gmail address."
    if isinstance(exc, smtplib.SMTPException):
        return f"The mail server returned an error: {exc}"[:300]
    if isinstance(exc, (socket.gaierror, socket.timeout, TimeoutError, ConnectionError, OSError)):
        return "Could not reach the mail server. Check the internet connection and try again."
    return f"The email could not be sent ({exc.__class__.__name__}). Please try again in a minute."


def _html_of(message):
    for content, mimetype in getattr(message, "alternatives", []) or []:
        if mimetype == "text/html":
            return content
    return ""


def _record(message, status, error=""):
    from .models import OutboxMessage

    try:
        OutboxMessage.objects.create(
            to=", ".join(message.to)[:500],
            subject=(message.subject or "")[:255],
            body=message.body or "",
            html=_html_of(message),
            status=status,
            error=(error or "")[:500],
        )
    except Exception:  # logging must never break sending
        logger.exception("Could not record outgoing email")


class LoggingSMTPBackend(SMTPBackend):
    def send_messages(self, email_messages):
        sent = 0
        for message in email_messages:
            demo = [addr for addr in message.recipients() if is_demo_address(addr)]
            if demo:
                text = f"{', '.join(demo)} is a demo address, so no email was sent. Use a real email address."
                _record(message, "skipped", text)
                logger.info("Email to %s skipped: %s", message.to, text)
                if not self.fail_silently:
                    raise DemoAddressError(text)
                continue
            try:
                count = super().send_messages([message]) or 0
            except Exception as exc:
                _record(message, "failed", friendly_email_error(exc) + f" ({exc.__class__.__name__}: {exc})")
                logger.error("Email to %s failed: %s", message.to, exc)
                if not self.fail_silently:
                    raise
                continue
            _record(message, "sent" if count else "failed", "" if count else "SMTP server did not accept the email")
            sent += count
        return sent


class NotConfiguredBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        for message in email_messages:
            _record(message, "failed", friendly_email_error(EmailNotConfigured()))
        logger.warning("Email is not set up (.env): %d email(s) not sent.", len(email_messages))
        if not self.fail_silently:
            raise EmailNotConfigured("Email is not set up in .env")
        return 0


def run_in_background(func, *args, **kwargs):
    """Run func in a thread (fast pages) unless MESSAGING_ASYNC is off (tests)."""
    if not getattr(settings, "MESSAGING_ASYNC", False):
        return func(*args, **kwargs)

    def runner():
        try:
            func(*args, **kwargs)
        except Exception:
            logger.exception("Background message failed")
        finally:
            close_old_connections()

    threading.Thread(target=runner, daemon=True).start()
    return None


def _logo_bytes():
    path = finders.find("images/logo-mark-128.png")
    if not path:
        return b""
    with open(path, "rb") as fh:
        return fh.read()


class BrandedEmail(EmailMultiAlternatives):
    """HTML email with the StockEase logo embedded (cid:stockease-logo), on every Django version.

    The logo is placed next to the HTML part inside a multipart/related container, so mail apps
    show it inside the email (not as an attachment) and other attachments (PDFs) stay normal.
    """

    logo = b""

    def message(self, *args, **kwargs):
        msg = super().message(*args, **kwargs)
        if self.logo:
            try:
                if django.VERSION >= (6, 0):
                    self._embed_modern(msg)
                else:
                    self._embed_classic(msg)
            except Exception:  # a logo problem must never stop an email
                logger.exception("Could not embed the logo")
        return msg

    def _embed_modern(self, msg):
        # Django 6+: Python's modern email API.
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                part.add_related(self.logo, maintype="image", subtype="png", cid="<stockease-logo>",
                                 disposition="inline", filename="stockease.png")
                return

    def _embed_classic(self, msg):
        # Django 5.x: legacy MIME classes.
        image = MIMEImage(self.logo, _subtype="png")
        image.add_header("Content-ID", "<stockease-logo>")
        image.add_header("Content-Disposition", "inline", filename="stockease.png")
        for container in msg.walk():
            if not container.is_multipart():
                continue
            payload = container.get_payload()
            for index, part in enumerate(payload):
                if part.get_content_type() == "text/html":
                    related = MIMEMultipart("related")
                    related.attach(part)
                    related.attach(image)
                    payload[index] = related
                    return


def send_branded_email(*, to, subject, template, context=None, attachments=None, reply_to=None, fail_silently=False):
    """Render emails/<template>.txt + .html and send. Returns 1 when accepted by the server."""
    context = {
        "SITE_NAME": settings.SITE_NAME,
        "SHOP_ADDRESS": settings.SHOP_ADDRESS,
        "SHOP_PHONE": settings.SHOP_PHONE,
        "SHOP_EMAIL": settings.SHOP_EMAIL,
        **(context or {}),
    }
    text = render_to_string(f"emails/{template}.txt", context)
    html = render_to_string(f"emails/{template}.html", context)
    message = BrandedEmail(
        subject=subject, body=text, from_email=settings.DEFAULT_FROM_EMAIL,
        to=[to] if isinstance(to, str) else list(to), reply_to=reply_to,
    )
    message.attach_alternative(html, "text/html")
    message.logo = _logo_bytes()
    for name, content, mimetype in attachments or []:
        message.attach(name, content, mimetype)
    return message.send(fail_silently=fail_silently)
