"""Variables available in every template (see FRONTEND_GUIDE.md, section 4)."""

from django.conf import settings


def site(request):
    user = getattr(request, "user", None)
    is_manager = bool(user and user.is_authenticated and getattr(user, "is_manager", False))

    context = {
        "SITE_NAME": settings.SITE_NAME,
        "CURRENCY": settings.CURRENCY,
        "SHOP_ADDRESS": settings.SHOP_ADDRESS,
        "SHOP_PHONE": settings.SHOP_PHONE,
        # Shared pages extend this so cashiers get the phone layout and managers the PC layout.
        "base_template": "layouts/manager_base.html" if is_manager else "layouts/cashier_base.html",
        "pending_reorder_count": 0,
        "pending_approval_count": 0,
    }

    if is_manager:
        from apps.accounts.models import User
        from apps.reorders.models import ReorderRequest

        context["pending_reorder_count"] = ReorderRequest.objects.open().count()
        # Only sign-ups that verified their email + phone need the manager's attention.
        context["pending_approval_count"] = (
            User.objects.filter(is_approved=False, email_verified=True, phone_verified=True)
            .exclude(role=User.Role.ADMIN).count()
        )
    return context
