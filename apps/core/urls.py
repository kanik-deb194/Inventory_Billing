from django.urls import path

from . import datasets, views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/manager/", views.manager_dashboard, name="manager_dashboard"),
    path("dashboard/cashier/", views.cashier_dashboard, name="cashier_dashboard"),
    path("dev/inbox/", views.dev_inbox, name="dev_inbox"),
    path("data/<slug:kind>/export/", datasets.export_data, name="export_data"),
    path("data/<slug:kind>/template/", datasets.import_template, name="import_template"),
    path("data/<slug:kind>/import/", datasets.import_data, name="import_data"),
]
