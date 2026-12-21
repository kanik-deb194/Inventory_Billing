"""
Sign-up verification: an email link + a 6-digit SMS code.

* The email link uses a one-time token (like password reset). It stops working as soon as the
  email is verified, and after EMAIL_VERIFICATION_MAX_AGE.
* The SMS code is random, stored only as a hash, lives 10 minutes and allows 5 tries.
* The "verify" page is addressed by a signed token, so nobody can open someone else's page by
  guessing a number.
"""

import hashlib
import hmac
import secrets

from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core import signing
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.crypto import constant_time_compare
from django.utils.http import base36_to_int, urlsafe_base64_encode

from apps.core.mail import run_in_background, send_branded_email
from apps.core.sms import send_sms

from .models import PhoneVerification, User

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
def send_verification_email(request, user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = email_token_generator.make_token(user)
    link = request.build_absolute_uri(reverse("accounts:verify_email", args=[uid, token]))
    hours = settings.EMAIL_VERIFICATION_MAX_AGE // 3600
    run_in_background(
        send_branded_email,
        to=user.email,
        subject=f"Confirm your email for {settings.SITE_NAME}",
        template="verify_email",
        context={"user_name": user.first_name or user.username, "link": link, "hours": hours},
        fail_silently=True,
    )


# ---------------------------------------------------------------------------
# SMS code
# ---------------------------------------------------------------------------
def _hash_code(user, code):
    key = force_bytes(settings.SECRET_KEY)
    return hmac.new(key, f"{user.pk}:{code}".encode(), hashlib.sha256).hexdigest()


def seconds_until_resend(user):
    record = PhoneVerification.objects.filter(user=user).first()
    if not record:
        return 0
    elapsed = (timezone.now() - record.sent_at).total_seconds()
    return max(0, int(settings.RESEND_COOLDOWN - elapsed))


def send_phone_code(user):
    """Create a fresh code and text it. Returns (ok, error)."""
    code = f"{secrets.randbelow(1_000_000):06d}"
    PhoneVerification.objects.update_or_create(
        user=user,
        defaults={"phone": user.phone, "code_hash": _hash_code(user, code), "attempts": 0, "sent_at": timezone.now()},
    )
    minutes = settings.PHONE_CODE_TTL // 60
    body = f"{settings.SITE_NAME}: your verification code is {code}. It expires in {minutes} minutes. Don't share it."
    return send_sms(user.phone, body)


def check_phone_code(user, code):
    """Returns (ok, message)."""
    record = PhoneVerification.objects.filter(user=user).first()
    if not record or record.phone != user.phone:
        return False, "No code was sent yet. Tap “Send a new code”."
    if (timezone.now() - record.sent_at).total_seconds() > settings.PHONE_CODE_TTL:
        return False, "This code has expired. Tap “Send a new code”."
    if record.attempts >= settings.PHONE_CODE_MAX_ATTEMPTS:
        return False, "Too many wrong codes. Tap “Send a new code”."
    code = "".join(ch for ch in (code or "") if ch.isdigit())
    if len(code) != 6 or not hmac.compare_digest(record.code_hash, _hash_code(user, code)):
        record.attempts += 1
        record.save(update_fields=["attempts"])
        left = settings.PHONE_CODE_MAX_ATTEMPTS - record.attempts
        return False, f"That code is not right. {left} tr{'y' if left == 1 else 'ies'} left." if left else (
            "Too many wrong codes. Tap “Send a new code”."
        )
    record.delete()
    user.phone_verified = True
    user.save(update_fields=["phone_verified"])
    return True, "Your phone number is verified."


def notify_managers_if_ready(request, user):
    """When both checks pass, tell the managers someone is waiting for approval."""
    if not user.is_verified:
        return
    managers = list(
        User.objects.filter(role=User.Role.MANAGER, is_active=True).exclude(email="").values_list("email", flat=True)
    )
    if not managers:
        return
    run_in_background(
        send_branded_email,
        to=managers,
        subject=f"New cashier waiting for approval: {user.get_full_name() or user.username}",
        template="approval_needed",
        context={
            "member": user,
            "link": request.build_absolute_uri(reverse("accounts:staff_list")),
        },
        fail_silently=True,
    )
