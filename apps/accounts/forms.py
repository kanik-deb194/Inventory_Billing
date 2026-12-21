from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordResetForm, UserCreationForm
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.urls import reverse_lazy
from django.utils.text import format_lazy

from apps.core.phone import normalize_phone
from apps.core.validators import validate_plain_text

from .models import User


class LoginForm(AuthenticationForm):
    username = forms.CharField(
        max_length=150, widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "username", "placeholder": "Your username"})
    )
    password = forms.CharField(
        strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "current-password", "placeholder": "Your password"})
    )
    remember_me = forms.BooleanField(required=False, initial=True, label="Remember me for 30 days")

    verify_url = None  # set when the account still has to verify its email

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.is_site_admin:
            raise ValidationError(
                "This is the site admin account. It only works on the Admin Page (button below).", code="admin"
            )

    def clean(self):
        from . import security

        username = self.cleaned_data.get("username") or ""
        password = self.cleaned_data.get("password") or ""
        if username and security.is_locked(self.request, username):
            raise ValidationError(
                "Too many failed attempts. For your security, please wait 15 minutes and try again.", code="locked"
            )
        try:
            cleaned = super().clean()
        except ValidationError:
            security.register_failure(self.request, username)
            # Only explain a blocked account when the password is right (no hints for attackers).
            user = User.objects.filter(username__iexact=username).first() if username else None
            if user and password and user.check_password(password):
                if not user.is_approved and not user.is_verified:
                    from .verification import verify_page_url

                    self.verify_url = verify_page_url(user)
                    raise ValidationError(
                        "Please verify your email address first (open the link we emailed you), then a manager can approve your account.",
                        code="unverified",
                    )
                if not user.is_approved:
                    raise ValidationError(
                        "Your account is waiting for a manager's approval. You can log in once it is approved.",
                        code="pending",
                    )
                if not user.is_active:
                    raise ValidationError("This account has been disabled. Please contact a manager.", code="inactive")
            raise
        security.clear_failures(self.request, username)
        return cleaned


class _NameFieldsMixin:
    def clean_first_name(self):
        value = self.cleaned_data.get("first_name", "").strip()
        validate_plain_text(value)
        return value

    def clean_last_name(self):
        value = self.cleaned_data.get("last_name", "").strip()
        validate_plain_text(value)
        return value

    def clean_phone(self):
        value = (self.cleaned_data.get("phone") or "").strip()
        if not value:
            if self.fields["phone"].required:
                raise ValidationError("Enter your mobile number.")
            return ""
        phone = normalize_phone(value)
        qs = User.objects.filter(phone=phone)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("This phone number is already used by another account.")
        return phone

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if email:
            qs = User.objects.filter(email__iexact=email)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError("An account with this email already exists.")
        return email


class SignUpForm(_NameFieldsMixin, UserCreationForm):
    """Public sign-up. New accounts are always cashiers; only a manager can promote them."""

    first_name = forms.CharField(max_length=150, required=True)
    last_name = forms.CharField(max_length=150, required=False)
    email = forms.EmailField(
        required=True, help_text="We'll send a link to this address. It must be a real inbox you can open."
    )
    phone = forms.CharField(
        label="Mobile number", max_length=20, required=True,
        help_text="For the shop's staff records. Example: 01712345678 or +8801712345678.",
        widget=forms.TextInput(attrs={"inputmode": "tel", "autocomplete": "tel", "placeholder": "01712345678"}),
    )

    accept_terms = forms.BooleanField(
        required=True, label="I agree to the Terms & Conditions and the Privacy Policy",
        error_messages={"required": "Please read and accept the Terms & Conditions and the Privacy Policy."},
        help_text=format_lazy(
            'Read the <a href="{}" target="_blank" rel="noopener" class="font-semibold text-forest underline">Terms &amp; Conditions</a> '
            'and the <a href="{}" target="_blank" rel="noopener" class="font-semibold text-forest underline">Privacy Policy</a>. '
            "StockEase is a university project (CSE 4165, UIU), not a real shop.",
            reverse_lazy("core:terms"), reverse_lazy("core:privacy"),
        ),
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email", "phone")

    def clean_email(self):
        from apps.core.mail import is_demo_address

        email = super().clean_email()
        if email and is_demo_address(email):
            raise ValidationError("Please use a real email address you can open. We send a verification link to it.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.CASHIER
        user.is_active = False      # can't log in until a manager approves
        user.is_approved = False
        user.email_verified = False  # proven by clicking the link in the email
        if commit:
            user.save()
        return user


# The site admin role is never offered in the shop: managers can't create or see admins.
SHOP_ROLES = [(User.Role.MANAGER, "Manager"), (User.Role.CASHIER, "Cashier")]


class StaffCreateForm(SignUpForm):
    """Manager adds a staff member and chooses the role."""

    role = forms.ChoiceField(choices=SHOP_ROLES, initial=User.Role.CASHIER)

    class Meta(SignUpForm.Meta):
        fields = ("username", "first_name", "last_name", "email", "phone", "role")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["phone"].required = False
        self.fields["email"].help_text = ""
        self.fields["phone"].help_text = "Optional. Example: 01712345678."
        self.fields.pop("accept_terms")  # the person agrees when they first log in / sign up themselves

    def clean_email(self):
        return _NameFieldsMixin.clean_email(self)  # managers may use any address for staff they add

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = self.cleaned_data["role"]
        user.is_active = True       # created by a manager: approved straight away
        user.is_approved = True
        user.email_verified = True  # the manager vouches for this person
        if commit:
            user.save()
        return user


class StaffUpdateForm(_NameFieldsMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "phone", "role", "is_active")
        labels = {"is_active": "Account is active (can log in)"}

    def __init__(self, *args, editor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.editor = editor
        self.fields["role"].choices = SHOP_ROLES

    def clean(self):
        cleaned = super().clean()
        if self.editor and self.instance.pk == self.editor.pk:
            if cleaned.get("role") != User.Role.MANAGER:
                self.add_error("role", "You can't remove your own manager role.")
            if not cleaned.get("is_active"):
                self.add_error("is_active", "You can't disable your own account.")
        # Never leave the shop without an active manager.
        was_active_manager = self.instance.pk and User.objects.filter(
            pk=self.instance.pk, role=User.Role.MANAGER, is_active=True
        ).exists()
        stays_active_manager = cleaned.get("role") == User.Role.MANAGER and cleaned.get("is_active")
        if was_active_manager and not stays_active_manager:
            others = User.objects.filter(role=User.Role.MANAGER, is_active=True).exclude(pk=self.instance.pk)
            if not others.exists():
                raise ValidationError("This is the last active manager. Add another manager first.")
        return cleaned


class ProfileForm(_NameFieldsMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("avatar", "first_name", "last_name", "email", "phone")
        widgets = {
            "avatar": forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp", "data-image-input": "", "data-preview": "profile-avatar"}),
        }
        help_texts = {"avatar": "JPG, PNG or WebP, up to 2 MB. A square photo looks best."}


class EmailOrUsernameResetForm(PasswordResetForm):
    """Forgot password: accepts the account's email OR username and sends a branded HTML email."""

    email = forms.CharField(
        label="Email or username", max_length=254,
        widget=forms.TextInput(attrs={"autocomplete": "email", "autofocus": True, "placeholder": "you@example.com or your username"}),
    )

    def get_users(self, email):
        value = (email or "").strip()
        users = User.objects.filter(Q(email__iexact=value) | Q(username__iexact=value), is_active=True).exclude(email="")
        return (u for u in users if u.has_usable_password())

    send_error = ""  # set when the reset email could not be sent (shown on the next page)

    def send_mail(self, subject_template_name, email_template_name, context, from_email, to_email, html_email_template_name=None):
        from django.conf import settings
        from django.urls import reverse

        from apps.core.mail import DemoAddressError, friendly_email_error, send_branded_email

        user = context["user"]
        link = "{}://{}{}".format(
            context["protocol"], context["domain"],
            reverse("accounts:password_reset_confirm", args=[context["uid"], context["token"]]),
        )
        try:
            send_branded_email(
                to=to_email,
                subject=f"Reset your {settings.SITE_NAME} password",
                template="password_reset",
                context={"user_name": user.first_name or user.username, "username": user.username, "link": link,
                         "hours": settings.PASSWORD_RESET_TIMEOUT // 3600},
            )
        except DemoAddressError:
            pass  # demo accounts have made-up addresses; the page looks the same either way
        except Exception as exc:
            self.send_error = friendly_email_error(exc)
