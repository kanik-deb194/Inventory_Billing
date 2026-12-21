"""Phone number checks: normalise to the international E.164 format (+8801712345678)."""

import re

from django.conf import settings
from django.core.exceptions import ValidationError

# Bangladesh mobile numbers: 01[3-9] + 8 digits.
BD_MOBILE = re.compile(r"^01[3-9]\d{8}$")


def normalize_phone(value):
    """Return the number as +<country><number> or raise ValidationError."""
    raw = re.sub(r"[\s\-().]", "", value or "")
    if not raw:
        raise ValidationError("Enter a phone number.")
    region = getattr(settings, "DEFAULT_PHONE_REGION", "BD")
    if raw.startswith("00"):
        raw = "+" + raw[2:]
    if region == "BD":
        if raw.startswith("+880"):
            local = "0" + raw[4:]
        elif raw.startswith("880"):
            local = "0" + raw[3:]
        elif raw.startswith("+"):
            local = None
        else:
            local = raw
        if local is not None:
            if not BD_MOBILE.match(local):
                raise ValidationError("Enter a valid Bangladeshi mobile number, e.g. 01712345678.")
            return "+88" + local
    if not re.match(r"^\+[1-9]\d{7,14}$", raw):
        raise ValidationError("Enter the number in international format, e.g. +8801712345678.")
    return raw
