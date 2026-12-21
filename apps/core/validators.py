"""Reusable server-side validators (ground rule: check input on the server too)."""

import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator

phone_validator = RegexValidator(
    regex=r"^\+?[0-9][0-9\s\-]{6,18}[0-9]$",
    message="Enter a valid phone number, for example +8801712345678 or 01712345678.",
)

ALLOWED_IMAGE_EXTENSIONS = ("jpg", "jpeg", "png", "webp")


def validate_image_file(file):
    """Allow only small JPG / PNG / WebP images."""
    if not file:
        return
    max_mb = getattr(settings, "MAX_IMAGE_UPLOAD_MB", 2)
    if file.size > max_mb * 1024 * 1024:
        raise ValidationError(f"The image is too large. Maximum size is {max_mb} MB.")
    ext = file.name.rsplit(".", 1)[-1].lower() if "." in file.name else ""
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError("Only JPG, PNG or WebP images are allowed.")


def validate_plain_text(value):
    """Reject text that looks like HTML/script tags. Output is escaped anyway; this keeps data clean."""
    if value and re.search(r"<\s*/?\s*[a-zA-Z!]", value):
        raise ValidationError("Please don't use HTML tags (< >) in this field.")
