from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("login", views.login_view, name="login"),
    path("register", views.register_view, name="register"),
    path("forgot-password", views.forgot_password_view, name="forgot_password"),
    path("reset-password/<str:token>", views.reset_password_view, name="reset_password"),
    path("logout", views.logout_view, name="logout"),
    path("topup", views.topup, name="topup"),
    path("book", views.book, name="book"),
    path("cancel", views.cancel, name="cancel"),
    path("admin", views.admin_dashboard, name="admin_dashboard"),
    path("admin/session/create", views.admin_session_create, name="admin_session_create"),
    path("admin/session/update", views.admin_session_update, name="admin_session_update"),
    path("admin/session/delete", views.admin_session_delete, name="admin_session_delete"),
    path("admin/member/toggle-status", views.admin_member_toggle_status, name="admin_member_toggle_status"),
    path("admin/member/toggle-role", views.admin_member_toggle_role, name="admin_member_toggle_role"),
    path("admin/member/unlock", views.admin_member_unlock, name="admin_member_unlock"),
    path("admin/export/payments.csv", views.admin_export_payments_csv, name="admin_export_payments"),
    path("admin/export/bookings.csv", views.admin_export_bookings_csv, name="admin_export_bookings"),
    path("admin/export/audit.csv", views.admin_export_audit_csv, name="admin_export_audit"),
    path("admin/audit", views.audit_log_view, name="audit_log"),
    path("stats", views.stats_view, name="stats"),
    path("tests", views.tests_view, name="tests"),
]
