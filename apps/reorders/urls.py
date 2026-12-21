from django.urls import path

from . import views

app_name = "reorders"

urlpatterns = [
    path("", views.reorder_list, name="reorder_list"),
    path("<int:pk>/", views.reorder_detail, name="reorder_detail"),
    path("<int:pk>/purchase-order.pdf", views.purchase_order_download, name="purchase_order_pdf"),
    path("<int:pk>/status/", views.reorder_update_status, name="reorder_update_status"),
    path("notifications/", views.notification_log, name="notification_log"),
]
