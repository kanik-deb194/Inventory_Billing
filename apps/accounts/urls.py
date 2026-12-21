from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.StaffLoginView.as_view(), name="login"),
    path("logout/", views.StaffLogoutView.as_view(), name="logout"),
    path("signup/", views.signup, name="signup"),
    path("login/forget-me/", views.forget_me, name="forget_me"),
    path("verify/done/", views.verify_done, name="verify_done"),
    path("verify/<str:token>/", views.verify, name="verify"),
    path("verify/<str:token>/status/", views.verify_status, name="verify_status"),
    path("verify-email/<uidb64>/<token>/", views.verify_email, name="verify_email"),
    path("profile/", views.profile, name="profile"),
    path("password/change/", views.PasswordChangeView.as_view(), name="password_change"),
    path("password/reset/", views.PasswordResetView.as_view(), name="password_reset"),
    path("password/reset/sent/", views.PasswordResetDoneView.as_view(), name="password_reset_done"),
    path("password/reset/<uidb64>/<token>/", views.PasswordResetConfirmView.as_view(), name="password_reset_confirm"),
    path("password/reset/complete/", views.PasswordResetCompleteView.as_view(), name="password_reset_complete"),
    path("staff/", views.staff_list, name="staff_list"),
    path("staff/new/", views.staff_create, name="staff_create"),
    path("staff/<int:pk>/edit/", views.staff_update, name="staff_update"),
    path("staff/<int:pk>/approve/", views.staff_approve, name="staff_approve"),
    path("staff/<int:pk>/reject/", views.staff_reject, name="staff_reject"),
    path("staff/<int:pk>/confirm-email/", views.staff_confirm_email, name="staff_confirm_email"),
]
