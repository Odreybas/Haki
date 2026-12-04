from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .views import (
    AcceptAccountInvitationView,
    AccountActiveUpdateView,
    AccountAdministrationAuditListView,
    AccountInvitationListCreateView,
    AccountInvitationRevokeView,
    AccountRoleUpdateView,
    AccountUserListView,
    CurrentUserView,
    LogoutView,
    RegistrationView,
)

urlpatterns = [
    path("register/", RegistrationView.as_view(), name="register"),
    path("token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("me/", CurrentUserView.as_view(), name="current_user"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("invitations/accept/", AcceptAccountInvitationView.as_view(), name="accept-invitation"),
    path("admin/invitations/", AccountInvitationListCreateView.as_view(), name="account-invitation-list-create"),
    path("admin/invitations/<int:pk>/revoke/", AccountInvitationRevokeView.as_view(), name="account-invitation-revoke"),
    path("admin/users/", AccountUserListView.as_view(), name="account-user-list"),
    path("admin/users/<int:pk>/role/", AccountRoleUpdateView.as_view(), name="account-role-update"),
    path("admin/users/<int:pk>/active/", AccountActiveUpdateView.as_view(), name="account-active-update"),
    path("admin/audit/", AccountAdministrationAuditListView.as_view(), name="account-administration-audit"),
]
