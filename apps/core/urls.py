from django.urls import path

from . import datasets, views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/manager/", views.manager_dashboard, name="manager_dashboard"),
    path("dashboard/cashier/", views.cashier_dashboard, name="cashier_dashboard"),
    path("terms/", views.terms, name="terms"),
    path("privacy/", views.privacy, name="privacy"),
    path("team/", views.team_page, name="team"),
    path("notifications/", views.notification_list, name="notification_list"),
    path("notifications/feed/", views.notification_feed, name="notification_feed"),
    path("notifications/read-all/", views.notification_mark_all, name="notification_mark_all"),
    path("notifications/clear/", views.notification_clear, name="notification_clear"),
    path("notifications/<int:pk>/open/", views.notification_open, name="notification_open"),
    path("data/<slug:kind>/export/", datasets.export_data, name="export_data"),
    path("data/<slug:kind>/template/", datasets.import_template, name="import_template"),
    path("data/<slug:kind>/import/", datasets.import_data, name="import_data"),
]
