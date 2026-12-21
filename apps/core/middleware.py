"""Extra security headers (defence in depth against XSS and data leaks)."""

from django.conf import settings


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        img_sources = "'self' data: blob:"
        if settings.USE_CLOUDINARY:
            img_sources += " https://res.cloudinary.com"
        # No inline scripts are used anywhere, so scripts may only come from our own server.
        self.csp = (
            "default-src 'self'; "
            f"img-src {img_sources}; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "connect-src 'self'; "
            "font-src 'self' data:; "
            "frame-ancestors 'none'; "
            "form-action 'self'; "
            "base-uri 'self'; "
            "object-src 'none'"
        )

    def __call__(self, request):
        response = self.get_response(request)
        if not request.path.startswith("/admin/"):
            response.headers.setdefault("Content-Security-Policy", self.csp)
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        # Logged-in pages must not be cached (back button after logout shows nothing private).
        if getattr(request, "user", None) is not None and request.user.is_authenticated:
            response.headers.setdefault("Cache-Control", "no-store")
        return response
