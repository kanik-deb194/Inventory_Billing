from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models

from apps.core.validators import phone_validator, validate_image_file


class StaffUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        # The Django admin (superuser) is separate from the shop: it has its own "admin" role,
        # can't open the manager/cashier portals and is hidden from the manager's staff list.
        extra_fields.setdefault("role", User.Role.ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    """Staff account. Passwords are hashed by Django (PBKDF2), never stored as plain text."""

    class Role(models.TextChoices):
        MANAGER = "manager", "Manager"
        CASHIER = "cashier", "Cashier"
        ADMIN = "admin", "Site admin"

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.CASHIER, db_index=True)
    phone = models.CharField(max_length=20, blank=True, validators=[phone_validator])
    avatar = models.ImageField(
        "profile photo", upload_to="avatars/", blank=True, max_length=255, validators=[validate_image_file]
    )
    # Self sign-ups must prove their email is real (by clicking the emailed link) before approval.
    # The phone number is kept for the shop's records only.
    email_verified = models.BooleanField(default=True)
    verification_sent_at = models.DateTimeField(null=True, blank=True, editable=False)
    # Cashiers who sign up themselves wait for a manager's approval before they can log in.
    is_approved = models.BooleanField(default=True, db_index=True)
    approved_by = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="approved_users"
    )
    approved_at = models.DateTimeField(null=True, blank=True)

    objects = StaffUserManager()

    class Meta:
        ordering = ["username"]

    def __str__(self):
        return self.get_full_name() or self.username

    @property
    def is_manager(self):
        return self.role == self.Role.MANAGER

    @property
    def is_cashier(self):
        return self.role == self.Role.CASHIER

    @property
    def is_site_admin(self):
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def is_verified(self):
        return self.email_verified

    @property
    def initials(self):
        first = (self.first_name or self.username or "?")[:1]
        last = (self.last_name or "")[:1]
        return (first + last).upper()

    @property
    def is_pending_approval(self):
        return not self.is_approved
