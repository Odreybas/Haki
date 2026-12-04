from rest_framework.permissions import BasePermission

from .models import User


class HasAnyRole(BasePermission):
    allowed_roles = frozenset()

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in self.allowed_roles
        )


class IsComplainant(HasAnyRole):
    allowed_roles = {User.Role.COMPLAINANT}


class IsAdvocate(HasAnyRole):
    allowed_roles = {User.Role.ADVOCATE}


class IsACCOfficer(HasAnyRole):
    allowed_roles = {User.Role.ACC_OFFICER}


class IsCommissioner(HasAnyRole):
    allowed_roles = {User.Role.COMMISSIONER}


class IsSecretary(HasAnyRole):
    allowed_roles = {User.Role.SECRETARY}


class CanManageAccounts(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (
                user.is_superuser
                or user.role in {User.Role.SYSTEM_ADMINISTRATOR, User.Role.SECRETARY}
            )
        )
