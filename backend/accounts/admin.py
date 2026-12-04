from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import AccountAdministrationAudit, AccountInvitation, User


@admin.register(User)
class HakiUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("HAKI access", {"fields": ("role",)}),)
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("HAKI access", {"fields": ("email", "role")}),
    )
    list_display = ("username", "email", "role", "is_staff", "is_active")
    list_filter = ("role", "is_staff", "is_active")

    def save_model(self, request, obj, form, change):
        previous = (
            User.objects.filter(pk=obj.pk)
            .values("role", "is_active")
            .first()
            if change
            else None
        )
        super().save_model(request, obj, form, change)
        if not change:
            AccountAdministrationAudit.objects.create(
                event_type=AccountAdministrationAudit.EventType.ACCOUNT_ACTIVATED,
                actor=request.user,
                target_user=obj,
                details={"created_in_django_admin": True, "role": obj.role},
            )
            return
        if previous["role"] != obj.role:
            AccountAdministrationAudit.objects.create(
                event_type=AccountAdministrationAudit.EventType.ROLE_CHANGED,
                actor=request.user,
                target_user=obj,
                details={"previous_role": previous["role"], "new_role": obj.role},
            )
        if previous["is_active"] != obj.is_active:
            AccountAdministrationAudit.objects.create(
                event_type=(
                    AccountAdministrationAudit.EventType.ACCOUNT_REACTIVATED
                    if obj.is_active
                    else AccountAdministrationAudit.EventType.ACCOUNT_SUSPENDED
                ),
                actor=request.user,
                target_user=obj,
                details={"changed_in_django_admin": True},
            )


@admin.register(AccountInvitation)
class AccountInvitationAdmin(admin.ModelAdmin):
    list_display = ("email", "role", "invited_by", "created_at", "expires_at", "accepted_at", "revoked_at")
    list_filter = ("role", "created_at", "accepted_at", "revoked_at")
    search_fields = ("email", "invited_by__username")
    readonly_fields = (
        "email",
        "role",
        "first_name",
        "last_name",
        "token_digest",
        "invited_by",
        "accepted_user",
        "created_at",
        "expires_at",
        "accepted_at",
        "revoked_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AccountAdministrationAudit)
class AccountAdministrationAuditAdmin(admin.ModelAdmin):
    list_display = ("created_at", "event_type", "actor", "target_user", "invitation")
    list_filter = ("event_type", "created_at")
    search_fields = ("actor__username", "target_user__username", "invitation__email")
    readonly_fields = (
        "event_type",
        "actor",
        "target_user",
        "invitation",
        "details",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
