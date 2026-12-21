from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    path("sales/", views.sales_history, name="sales_history"),
    path("sales/pdf/", views.sales_history_pdf, name="sales_history_pdf"),
    path("stock/", views.stock_summary, name="stock_summary"),
    path("stock/pdf/", views.stock_summary_pdf, name="stock_summary_pdf"),
    path("best-sellers/", views.best_sellers, name="best_sellers"),
    path("best-sellers/pdf/", views.best_sellers_pdf, name="best_sellers_pdf"),
]
