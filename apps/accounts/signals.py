"""Friendly messages on log in / log out (ground rule: show a clear message)."""

from django.contrib import messages
from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.dispatch import receiver


@receiver(user_logged_in)
def on_login(sender, request, user, **kwargs):
    if request is not None and hasattr(request, "_messages"):
        messages.success(request, f"Welcome back, {user.first_name or user.username}!")


@receiver(user_logged_out)
def on_logout(sender, request, user, **kwargs):
    if request is not None and hasattr(request, "_messages"):
        messages.info(request, "You have been logged out.")
