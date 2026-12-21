"""Root URL configuration for the Inventory & Billing System."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from apps.core.views import favicon

urlpatterns = [
    path("favicon.ico", favicon),
    path("admin/", admin.site.urls),
    path("", include("apps.core.urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("inventory/", include("apps.inventory.urls")),
    path("billing/", include("apps.billing.urls")),
    path("reports/", include("apps.reports.urls")),
    path("reorders/", include("apps.reorders.urls")),
]

# Local image fallback (only used when Cloudinary is not configured).
if settings.DEBUG and not settings.USE_CLOUDINARY:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# Custom error pages (used when DEBUG = False).
handler400 = "apps.core.views.error_400"
handler403 = "apps.core.views.error_403"
handler404 = "apps.core.views.error_404"
handler500 = "apps.core.views.error_500"

admin.site.site_header = f"{settings.SITE_NAME} Admin"
admin.site.index_title = "Control everything in one place"
admin.site.site_title = settings.SITE_NAME
