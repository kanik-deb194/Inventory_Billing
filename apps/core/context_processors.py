"""Variables available in every template (see FRONTEND_GUIDE.md, section 4)."""

from django.conf import settings


def site(request):
    user = getattr(request, "user", None)
    is_manager = bool(user and user.is_authenticated and getattr(user, "is_manager", False))
    is_shop_user = bool(
        user and user.is_authenticated and getattr(user, "role", "") in ("manager", "cashier")
        and not getattr(user, "is_superuser", False)
    )

    context = {
        "SITE_NAME": settings.SITE_NAME,
        "CURRENCY": settings.CURRENCY,
        "SHOP_ADDRESS": settings.SHOP_ADDRESS,
        "SHOP_PHONE": settings.SHOP_PHONE,
        # Shared pages extend this so cashiers get the phone layout and managers the PC layout.
        "base_template": "layouts/manager_base.html" if is_manager else "layouts/cashier_base.html",
        # Public pages (Terms, Privacy, Team) keep the portal layout for logged-in staff.
        "public_base": (
            ("layouts/manager_base.html" if is_manager else "layouts/cashier_base.html")
            if is_shop_user else "layouts/public_base.html"
        ),
        "pending_reorder_count": 0,
        "pending_approval_count": 0,
        "show_bell": is_shop_user,
        "bell_unread": 0,
        "bell_items": [],
    }

    if is_shop_user:
        from .models import Notification

        mine = Notification.objects.filter(user=user)
        context["bell_unread"] = mine.filter(read_at__isnull=True).count()
        context["bell_items"] = mine[:8]  # evaluated only when the header shows the bell

    if is_manager:
        from apps.accounts.models import User
        from apps.reorders.models import ReorderRequest

        context["pending_reorder_count"] = ReorderRequest.objects.open().count()
        # Only sign-ups that verified their email need the manager's attention.
        context["pending_approval_count"] = (
            User.objects.filter(is_approved=False, email_verified=True)
            .exclude(role=User.Role.ADMIN).count()
        )
    return context
