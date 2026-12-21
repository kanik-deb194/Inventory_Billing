from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import verification
from .decorators import manager_required
from .forms import (
    EmailOrUsernameResetForm, LoginForm, ProfileForm, SignUpForm, StaffCreateForm, StaffUpdateForm,
)
from .models import User

REMEMBER_ME_SECONDS = 60 * 60 * 24 * 30  # 30 days
REMEMBER_COOKIE = "stockease_remember"
REMEMBER_SALT = "stockease.remember-username"


def shop_staff():
    """Managers and cashiers only. The site admin (Django superuser) is never shown in the shop."""
    return User.objects.exclude(role=User.Role.ADMIN).exclude(is_superuser=True)


def dev_inbox_available():
    return settings.DEBUG and not (settings.EMAIL_CONFIGURED and settings.SMS_CONFIGURED)


# ---------------------------------------------------------------------------
# Log in / log out / sign up
# ---------------------------------------------------------------------------
class StaffLoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def get_initial(self):
        initial = super().get_initial()
        # "Remember me" also remembers who you are: the username is filled in next time.
        username = self.request.get_signed_cookie(REMEMBER_COOKIE, default="", salt=REMEMBER_SALT)
        if username:
            initial["username"] = username
            initial["remember_me"] = True
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["remembered_username"] = self.request.get_signed_cookie(REMEMBER_COOKIE, default="", salt=REMEMBER_SALT)
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        if form.cleaned_data.get("remember_me"):
            # Stay logged in for 30 days, even after closing the browser.
            self.request.session.set_expiry(REMEMBER_ME_SECONDS)
            response.set_signed_cookie(
                REMEMBER_COOKIE, form.get_user().get_username(), salt=REMEMBER_SALT, max_age=REMEMBER_ME_SECONDS,
                httponly=True, samesite="Lax", secure=self.request.is_secure(),
            )
        else:
            self.request.session.set_expiry(0)  # ends when the browser closes
            response.delete_cookie(REMEMBER_COOKIE, samesite="Lax")
        return response

    def form_invalid(self, form):
        codes = {e.code for e in form.non_field_errors().as_data()}
        if "unverified" in codes:
            messages.warning(self.request, "Verify your email and phone to finish signing up.")
        elif "admin" in codes:
            messages.info(self.request, "The site admin signs in on the Admin Page.")
        elif "pending" in codes:
            messages.warning(self.request, "Your account is waiting for approval.")
        elif "locked" in codes:
            messages.error(self.request, "Too many failed attempts. Try again in 15 minutes.")
        else:
            messages.error(self.request, "Login failed. Check your username and password.")
        return super().form_invalid(form)


class StaffLogoutView(auth_views.LogoutView):
    http_method_names = ["post", "options"]


@require_POST
def forget_me(request):
    """'Not you?' on the login page: forget the remembered username."""
    response = redirect("accounts:login")
    response.delete_cookie(REMEMBER_COOKIE, samesite="Lax")
    return response


@require_http_methods(["GET", "POST"])
def signup(request):
    if request.user.is_authenticated:
        return redirect("core:home")
    form = SignUpForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            user = form.save()
            verification.send_verification_email(request, user)
            ok, _error = verification.send_phone_code(user)
            messages.success(request, f"Thanks, {user.first_name}! Now confirm your email and phone number.")
            if not ok:
                messages.warning(request, "We couldn't send the SMS code right now. Tap “Send a new code” to try again.")
            return redirect(verification.verify_page_url(user))
        messages.error(request, "Please fix the errors below.")
    return render(request, "accounts/signup.html", {"form": form})


# ---------------------------------------------------------------------------
# Sign-up verification (email link + SMS code)
# ---------------------------------------------------------------------------
def _verify_state(user, token):
    return {
        "email_verified": user.email_verified,
        "phone_verified": user.phone_verified,
        "done": user.is_verified,
        "next": reverse("accounts:verify_done") if user.is_verified else "",
        "resend_in": verification.seconds_until_resend(user),
    }


@never_cache
@require_http_methods(["GET", "POST"])
def verify(request, token):
    user = verification.user_from_page_token(token)
    if user is None:
        messages.error(request, "This verification page has expired or was already completed. Please log in.")
        return redirect("accounts:login")
    if user.is_verified:
        return redirect("accounts:verify_done")

    code_error = ""
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "code" and not user.phone_verified:
            ok, text = verification.check_phone_code(user, request.POST.get("code", ""))
            if ok:
                messages.success(request, text)
                verification.notify_managers_if_ready(request, user)
                return redirect(request.path if not user.is_verified else reverse("accounts:verify_done"))
            code_error = text
            messages.error(request, text)
        elif action == "resend_sms" and not user.phone_verified:
            wait = verification.seconds_until_resend(user)
            if wait:
                messages.warning(request, f"Please wait {wait} seconds before asking for another code.")
            else:
                ok, error = verification.send_phone_code(user)
                if ok:
                    messages.success(request, f"A new code was sent to {user.phone}.")
                else:
                    messages.error(request, "The SMS could not be sent. Check the number or try again later.")
            return redirect(request.path)
        elif action == "resend_email" and not user.email_verified:
            verification.send_verification_email(request, user)
            messages.success(request, f"A new verification link was sent to {user.email}.")
            return redirect(request.path)
        else:
            return redirect(request.path)

    context = {
        "member": user,
        "token": token,
        "state": _verify_state(user, token),
        "code_error": code_error,
        "dev_inbox": dev_inbox_available(),
    }
    return render(request, "accounts/verify.html", context)


@never_cache
@require_GET
def verify_status(request, token):
    """Polled by the verify page so it moves on by itself once the email link is clicked."""
    user = verification.user_from_page_token(token)
    if user is None:
        return JsonResponse({"done": True, "next": reverse("accounts:login")})
    return JsonResponse(_verify_state(user, token))


@never_cache
@require_GET
def verify_email(request, uidb64, token):
    """The link from the email. On success it goes straight to the next step (redirect, so the
    link page itself never stays in the browser history)."""
    try:
        user = User.objects.get(pk=force_str(urlsafe_base64_decode(uidb64)))
    except (User.DoesNotExist, ValueError, TypeError, OverflowError):
        user = None
    if user is not None and user.email_verified:
        messages.info(request, "Your email is already verified.")
        if user.is_approved:
            return redirect("accounts:login")
        return redirect(verification.verify_page_url(user) if not user.phone_verified else reverse("accounts:verify_done"))
    if user is None or not verification.email_token_generator.check_token(user, token):
        messages.error(request, "This verification link is invalid or has expired. Log in to get a new one.")
        return redirect("accounts:login")
    user.email_verified = True
    user.save(update_fields=["email_verified"])
    messages.success(request, "Your email address is verified.")
    verification.notify_managers_if_ready(request, user)
    if not user.phone_verified:
        return redirect(verification.verify_page_url(user))
    return redirect("accounts:verify_done")


@never_cache
def verify_done(request):
    return render(request, "accounts/verify_done.html")


# ---------------------------------------------------------------------------
# Password reset (email is printed in the terminal) and password change
# ---------------------------------------------------------------------------
class PasswordResetView(auth_views.PasswordResetView):
    form_class = EmailOrUsernameResetForm
    template_name = "accounts/password_reset_form.html"
    email_template_name = "accounts/password_reset_email.txt"
    subject_template_name = "accounts/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")


class PasswordResetDoneView(auth_views.PasswordResetDoneView):
    template_name = "accounts/password_reset_done.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["dev_inbox"] = settings.DEBUG and not settings.EMAIL_CONFIGURED
        return context


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password_reset_complete")


class PasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    template_name = "accounts/password_reset_complete.html"


class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:profile")

    def form_valid(self, form):
        messages.success(self.request, "Your password was changed.")
        return super().form_valid(form)


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------
@login_required
@require_http_methods(["GET", "POST"])
def profile(request):
    form = ProfileForm(request.POST or None, request.FILES or None, instance=request.user)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "Your profile was updated.")
            return redirect("accounts:profile")
        messages.error(request, "Please fix the errors below.")
    return render(request, "accounts/profile.html", {"form": form})


# ---------------------------------------------------------------------------
# Staff management (manager only)
# ---------------------------------------------------------------------------
@manager_required
def staff_list(request):
    q = (request.GET.get("q") or "").strip()[:100]
    staff = shop_staff().filter(is_approved=True).order_by("role", "username")
    if q:
        staff = staff.filter(Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(email__icontains=q))
    page_obj = Paginator(staff, 20).get_page(request.GET.get("page"))
    context = {
        "staff": page_obj,
        "page_obj": page_obj,
        "pending": shop_staff().filter(is_approved=False).order_by("date_joined"),
        "q": q,
    }
    return render(request, "accounts/staff_list.html", context)


@manager_required
@require_POST
def staff_approve(request, pk):
    member = get_object_or_404(shop_staff(), pk=pk, is_approved=False)
    if not member.is_verified:
        messages.error(request, f"“{member.username}” hasn't verified their email and phone yet, so they can't be approved.")
        return redirect("accounts:staff_list")
    member.is_approved = True
    member.is_active = True
    member.approved_by = request.user
    member.approved_at = timezone.now()
    member.save(update_fields=["is_approved", "is_active", "approved_by", "approved_at"])
    messages.success(request, f"“{member.username}” was approved and can now log in.")
    return redirect("accounts:staff_list")


@manager_required
@require_POST
def staff_reject(request, pk):
    member = get_object_or_404(shop_staff(), pk=pk, is_approved=False)
    username = member.username
    member.delete()
    messages.info(request, f"The sign-up request from “{username}” was rejected and removed.")
    return redirect("accounts:staff_list")


@manager_required
@require_http_methods(["GET", "POST"])
def staff_create(request):
    form = StaffCreateForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            user = form.save()
            messages.success(request, f"{user.get_role_display()} account “{user.username}” was created.")
            return redirect("accounts:staff_list")
        messages.error(request, "Please fix the errors below.")
    return render(request, "accounts/staff_form.html", {"form": form})


@manager_required
@require_http_methods(["GET", "POST"])
def staff_update(request, pk):
    member = get_object_or_404(shop_staff(), pk=pk, is_approved=True)
    form = StaffUpdateForm(request.POST or None, instance=member, editor=request.user)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, f"“{member.username}” was updated.")
            return redirect("accounts:staff_list")
        messages.error(request, "Please fix the errors below.")
    return render(request, "accounts/staff_form.html", {"form": form, "object": member})
