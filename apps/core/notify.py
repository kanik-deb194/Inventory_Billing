"""
The notification bell: helpers that put items in people's bells.

    notify(user, title=..., body=..., url=..., topic="stock", kind="warning")
    notify_managers(...)  # every active manager
    notify_shop(...)      # every active manager and cashier

The site admin never gets shop notifications (the admin is not part of the shop).
Notifications older than KEEP_DAYS are cleaned up automatically, so the table stays small.
"""

import logging
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from .models import Notification

logger = logging.getLogger("apps.notify")
KEEP_DAYS = 60


def _shop_users(roles):
    User = get_user_model()
    return User.objects.filter(role__in=roles, is_active=True, is_approved=True).exclude(is_superuser=True)


def notify_many(users, *, title, body="", url="", topic="general", kind="info"):
    users = list(users)
    if not users:
        return 0
    try:
        Notification.objects.bulk_create([
            Notification(user=u, title=title[:140], body=(body or "")[:300], url=(url or "")[:300], topic=topic, kind=kind)
            for u in users
        ])
        Notification.objects.filter(created_at__lt=timezone.now() - timedelta(days=KEEP_DAYS)).delete()
    except Exception:  # a notification problem must never break a sale or a sign-up
        logger.exception("Could not create notifications")
        return 0
    return len(users)


def notify(user, **kwargs):
    return notify_many([user], **kwargs)


def notify_managers(**kwargs):
    User = get_user_model()
    return notify_many(_shop_users([User.Role.MANAGER]), **kwargs)


def notify_shop(**kwargs):
    User = get_user_model()
    return notify_many(_shop_users([User.Role.MANAGER, User.Role.CASHIER]), **kwargs)
