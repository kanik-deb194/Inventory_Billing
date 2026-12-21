"""Server-side role checks: a page is blocked even if someone types its link directly."""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def role_required(*roles):
    """Allow the view only for logged-in users whose role is in `roles`.

    Not logged in  -> redirected to the login page.
    Wrong role     -> 403 "Access denied" page.
    """

    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if request.user.role not in roles:
                raise PermissionDenied("You don't have permission to open this page.")
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator


def manager_required(view_func):
    from .models import User

    return role_required(User.Role.MANAGER)(view_func)


def staff_required(view_func):
    """Any logged-in staff member (cashier or manager)."""
    from .models import User

    return role_required(User.Role.MANAGER, User.Role.CASHIER)(view_func)
