"""Login brute-force protection: too many wrong passwords locks the username for a while."""

from django.core.cache import cache

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 15 * 60


def client_ip(request):
    if request is None:
        return "unknown"
    return request.META.get("REMOTE_ADDR", "unknown")


def _key(request, username):
    return f"login-fail:{client_ip(request)}:{(username or '').strip().lower()[:150]}"


def is_locked(request, username):
    return cache.get(_key(request, username), 0) >= MAX_FAILED_ATTEMPTS


def register_failure(request, username):
    key = _key(request, username)
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, LOCKOUT_SECONDS)
    return cache.get(key, 0)


def clear_failures(request, username):
    cache.delete(_key(request, username))
