from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.utils import timezone
from django.utils.html import format_html

from .models import User


@admin.register(User)
class StaffUserAdmin(UserAdmin):
    list_display = ("username", "full_name", "role", "email_verified", "is_approved", "is_active",
                    "is_superuser", "password_hash_preview")
    list_filter = ("role", "is_approved", "email_verified", "is_active", "is_staff", "is_superuser")
    readonly_fields = ("stored_password_hash", "approved_by", "approved_at", "last_login", "date_joined")
    fieldsets = UserAdmin.fieldsets + (
        ("Shop role, verification and approval", {"fields": (
            "role", "avatar", "phone", "email_verified", "is_approved", "approved_by", "approved_at",
        )}),
        ("Password as stored in the database", {"fields": ("stored_password_hash",)}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (("Shop role", {"fields": ("role",)}),)
    actions = ["approve_users", "mark_email_verified"]

    @admin.display(description="Full name", ordering="first_name")
    def full_name(self, obj):
        return obj.get_full_name() or "—"

    @admin.display(description="Password hash")
    def password_hash_preview(self, obj):
        return format_html('<code title="{}">{}…</code>', obj.password, obj.password[:32])

    @admin.display(description="Stored password hash")
    def stored_password_hash(self, obj):
        return format_html(
            '<code style="word-break:break-all">{}</code><br><small>Passwords are never stored as plain text. '
            "This is the PBKDF2-SHA256 hash Django keeps in the database.</small>",
            obj.password,
        )

    @admin.action(description="Approve selected sign-ups")
    def approve_users(self, request, queryset):
        count = queryset.filter(is_approved=False).exclude(role=User.Role.ADMIN).update(
            is_approved=True, is_active=True, approved_by=request.user, approved_at=timezone.now()
        )
        self.message_user(request, f"{count} account(s) approved.", messages.SUCCESS)

    @admin.action(description="Mark email as verified (if the email could not be delivered)")
    def mark_email_verified(self, request, queryset):
        count = queryset.filter(email_verified=False).update(email_verified=True)
        self.message_user(request, f"{count} account(s) marked as email-verified.", messages.SUCCESS)
