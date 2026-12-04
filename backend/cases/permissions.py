from rest_framework.permissions import BasePermission

from accounts.models import User
from accounts.permissions import HasAnyRole


CASE_TEAM_ROLE_MAP = {
    User.Role.INTAKE_OFFICER: "intake",
    User.Role.INVESTIGATING_OFFICER: "investigation",
    User.Role.MEDIATOR: "reconciliation",
    User.Role.LEGAL_OFFICER: "legal_review",
    User.Role.COMMISSIONER: "commissioner_review",
}

CASE_TEAM_ROLES = frozenset(CASE_TEAM_ROLE_MAP)
LEGACY_CASE_ACCESS_ROLES = {
    User.Role.ACC_OFFICER,
    User.Role.COMMISSIONER,
    User.Role.SECRETARY,
}
CASE_OPERATIONS_ROLES = LEGACY_CASE_ACCESS_ROLES | CASE_TEAM_ROLES


def user_can_access_complaint(user, complaint):
    if not user or not user.is_authenticated:
        return False
    if user.role == User.Role.COMPLAINANT:
        return complaint.complainant_id == user.id
    if user.role == User.Role.ADVOCATE:
        profile = getattr(user, "advocate_profile", None)
        return profile is not None and complaint.advocate_id == profile.id
    if user.role in LEGACY_CASE_ACCESS_ROLES:
        return True
    return complaint.case_assignments.filter(
        assignee=user,
        is_active=True,
    ).exists()


class IsCaseOperationsPrivileged(HasAnyRole):
    allowed_roles = CASE_OPERATIONS_ROLES


class IsInstitutionalReportingUser(HasAnyRole):
    allowed_roles = CASE_OPERATIONS_ROLES | {User.Role.OVERSIGHT_READER}


class CanManageCaseAssignments(HasAnyRole):
    allowed_roles = {User.Role.ACC_OFFICER, User.Role.SECRETARY}


class IsComplainantOwner(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, complaint):
        return user_can_access_complaint(request.user, complaint)
