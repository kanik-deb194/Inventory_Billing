"""
Sign-up verification by email.

* The person signs up with their email and mobile number (the number is kept for the shop's
  records; it is checked for format and uniqueness but not verified).
* We email a one-time link (like password reset). It stops working as soon as the email is
  verified, and after EMAIL_VERIFICATION_MAX_AGE.
* The "verify" page is addressed by a signed token, so nobody can open someone else's page by
  guessing a number. It updates by itself when the link is clicked on any device.
"""

import logging

from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core import signing
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.utils.encoding import force_bytes
from django.utils.http import base36_to_int, urlsafe_base64_encode

from apps.core.mail import friendly_email_error, run_in_background, send_branded_email

from .models import User

logger = logging.getLogger("apps.accounts")
PAGE_SALT = "stockease.verify-page"


class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    key_salt = "stockease.email-verification"

    def _make_hash_value(self, user, timestamp):
        return f"{user.pk}{user.email}{user.email_verified}{timestamp}"

    def check_token(self, user, token):
        """Same as password reset, but with its own age limit (EMAIL_VERIFICATION_MAX_AGE)."""
        if not (user and token):
            return False
        try:
            ts_b36, _hash = token.split("-")
            ts = base36_to_int(ts_b36)
        except ValueError:
            return False
        for secret in [self.secret, *self.secret_fallbacks]:
            if constant_time_compare(self._make_token_with_timestamp(user, ts, secret), token):
                break
        else:
            return False
        return self._num_seconds(self._now()) - ts <= settings.EMAIL_VERIFICATION_MAX_AGE


email_token_generator = EmailVerificationTokenGenerator()


# ---------------------------------------------------------------------------
# Verify page token
# ---------------------------------------------------------------------------
def page_token(user):
    return signing.dumps(user.pk, salt=PAGE_SALT, compress=True)


def user_from_page_token(token):
    try:
        pk = signing.loads(token, salt=PAGE_SALT, max_age=settings.EMAIL_VERIFICATION_MAX_AGE * 7)
    except signing.BadSignature:
        return None
    return User.objects.filter(pk=pk, is_approved=False).first()


def verify_page_url(user):
    return reverse("accounts:verify", args=[page_token(user)])


# ---------------------------------------------------------------------------
# Email link
# ---------------------------------------------------------------------------
def seconds_until_resend(user):
    if not user.verification_sent_at:
        return 0
    elapsed = (timezone.now() - user.verification_sent_at).total_seconds()
    return max(0, int(settings.RESEND_COOLDOWN - elapsed))


def send_verification_email(request, user):
    """Send the link right away (so we can tell the person if it failed). Returns (ok, error)."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = email_token_generator.make_token(user)
    link = request.build_absolute_uri(reverse("accounts:verify_email", args=[uid, token]))
    hours = settings.EMAIL_VERIFICATION_MAX_AGE // 3600
    user.verification_sent_at = timezone.now()
    user.save(update_fields=["verification_sent_at"])
    try:
        send_branded_email(
            to=user.email,
            subject=f"Confirm your email for {settings.SITE_NAME}",
            template="verify_email",
            context={"user_name": user.first_name or user.username, "link": link, "hours": hours},
        )
    except Exception as exc:
        logger.error("Verification email to %s failed: %s", user.email, exc)
        return False, friendly_email_error(exc)
    return True, ""


def mark_email_verified(request, user):
    user.email_verified = True
    user.save(update_fields=["email_verified"])
    notify_managers(request, user)


def notify_managers(request, user):
    """Someone verified their email and now waits for approval: bell + email for every manager."""
    from apps.core.notify import notify_managers as bell

    name = user.get_full_name() or user.username
    bell(
        title="New cashier waiting for approval",
        body=f"{name} (@{user.username}) verified their email. Approve or reject the request.",
        url=reverse("accounts:staff_list") + "#pending",
        topic="signup", kind="warning",
    )
    managers = list(
        User.objects.filter(role=User.Role.MANAGER, is_active=True).exclude(email="").values_list("email", flat=True)
    )
    if not managers:
        return
    run_in_background(
        send_branded_email,
        to=managers,
        subject=f"New cashier waiting for approval: {name}",
        template="approval_needed",
        context={"member": user, "link": request.build_absolute_uri(reverse("accounts:staff_list"))},
        fail_silently=True,
    )
