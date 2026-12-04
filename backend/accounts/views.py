import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.generics import CreateAPIView, ListAPIView, RetrieveAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError

from .models import AccountAdministrationAudit, AccountInvitation, User
from .permissions import CanManageAccounts
from .serializers import (
    AcceptAccountInvitationSerializer,
    AccountActiveUpdateSerializer,
    AccountAdministrationAuditSerializer,
    AccountInvitationCreateSerializer,
    AccountInvitationSerializer,
    AccountRoleUpdateSerializer,
    AccountUserSerializer,
    RegistrationSerializer,
    UserProfileSerializer,
)


class RegistrationView(CreateAPIView):
    serializer_class = RegistrationSerializer
    permission_classes = [AllowAny]


class CurrentUserView(RetrieveAPIView):
    serializer_class = UserProfileSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get("refresh")
        if not refresh_token:
            return Response(
                {"detail": "A refresh token is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            RefreshToken(refresh_token).blacklist()
        except TokenError:
            return Response(
                {"detail": "Invalid or expired refresh token."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class AccountInvitationListCreateView(APIView):
    permission_classes = [IsAuthenticated, CanManageAccounts]

    def get(self, request):
        invitations = AccountInvitation.objects.select_related("invited_by")
        return Response(AccountInvitationSerializer(invitations, many=True).data)

    @transaction.atomic
    def post(self, request):
        serializer = AccountInvitationCreateSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        raw_token = secrets.token_urlsafe(32)
        invitation = AccountInvitation.objects.create(
            **serializer.validated_data,
            token_digest=hashlib.sha256(raw_token.encode()).hexdigest(),
            invited_by=request.user,
            expires_at=timezone.now()
            + timedelta(hours=settings.ACCOUNT_INVITATION_TTL_HOURS),
        )
        AccountAdministrationAudit.objects.create(
            event_type=AccountAdministrationAudit.EventType.INVITATION_CREATED,
            actor=request.user,
            invitation=invitation,
            details={"role": invitation.role},
        )
        frontend_base_url = settings.FRONTEND_BASE_URL or (
            f"{request.scheme}://{request.get_host()}"
        )
        accept_url = (
            f"{frontend_base_url.rstrip('/')}/accept-invitation#token={raw_token}"
        )
        return Response(
            {
                **AccountInvitationSerializer(invitation).data,
                "accept_url": accept_url,
                "delivery": "manual_link",
            },
            status=status.HTTP_201_CREATED,
        )


class AccountInvitationRevokeView(APIView):
    permission_classes = [IsAuthenticated, CanManageAccounts]

    @transaction.atomic
    def post(self, request, pk):
        invitation = get_object_or_404(
            AccountInvitation.objects.select_for_update(),
            pk=pk,
        )
        if not invitation.is_pending:
            return Response(
                {"detail": "Only a pending invitation can be revoked."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        invitation.revoked_at = timezone.now()
        invitation.save(update_fields=("revoked_at",))
        AccountAdministrationAudit.objects.create(
            event_type=AccountAdministrationAudit.EventType.INVITATION_REVOKED,
            actor=request.user,
            invitation=invitation,
            details={"role": invitation.role},
        )
        return Response(AccountInvitationSerializer(invitation).data)


class AcceptAccountInvitationView(APIView):
    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request):
        raw_token = request.data.get("token")
        if not isinstance(raw_token, str) or not raw_token:
            return Response(
                {"detail": "Invitation is invalid, expired or no longer active."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        digest = hashlib.sha256(raw_token.encode()).hexdigest()
        invitation = (
            AccountInvitation.objects.select_for_update()
            .filter(token_digest=digest)
            .first()
        )
        if invitation is None or not invitation.is_pending:
            return Response(
                {"detail": "Invitation is invalid, expired or no longer active."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = AcceptAccountInvitationSerializer(
            data=request.data,
            context={"invitation": invitation},
        )
        serializer.is_valid(raise_exception=True)
        if User.objects.filter(email__iexact=invitation.email).exists():
            return Response(
                {"detail": "An account already exists for this invitation email."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    username=serializer.validated_data["username"],
                    email=invitation.email,
                    password=serializer.validated_data["password"],
                    first_name=invitation.first_name,
                    last_name=invitation.last_name,
                    role=invitation.role,
                )
        except IntegrityError:
            return Response(
                {"username": "This username or email is already in use."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        invitation.accepted_user = user
        invitation.accepted_at = timezone.now()
        invitation.save(update_fields=("accepted_user", "accepted_at"))
        AccountAdministrationAudit.objects.create(
            event_type=AccountAdministrationAudit.EventType.ACCOUNT_ACTIVATED,
            actor=user,
            target_user=user,
            invitation=invitation,
            details={"role": user.role},
        )
        return Response(
            {
                "detail": "Account activated. You can now sign in.",
                "username": user.username,
            },
            status=status.HTTP_201_CREATED,
        )


class AccountUserListView(ListAPIView):
    permission_classes = [IsAuthenticated, CanManageAccounts]
    serializer_class = AccountUserSerializer
    queryset = User.objects.all().order_by("username")


class AccountRoleUpdateView(APIView):
    permission_classes = [IsAuthenticated, CanManageAccounts]

    @transaction.atomic
    def post(self, request, pk):
        user = get_object_or_404(User.objects.select_for_update(), pk=pk)
        if user.pk == request.user.pk:
            return Response(
                {"detail": "You cannot change your own account role."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if user.role == User.Role.SYSTEM_ADMINISTRATOR and not request.user.is_superuser:
            return Response(
                {"detail": "Only a Django superuser can change a System Administrator role."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = AccountRoleUpdateSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        new_role = serializer.validated_data["role"]
        if user.role == new_role:
            return Response(
                {"detail": "The account already has this role."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        previous_role = user.role
        user.role = new_role
        user.save(update_fields=("role",))
        AccountAdministrationAudit.objects.create(
            event_type=AccountAdministrationAudit.EventType.ROLE_CHANGED,
            actor=request.user,
            target_user=user,
            details={
                "previous_role": previous_role,
                "new_role": new_role,
                "notes": serializer.validated_data.get("notes", ""),
            },
        )
        return Response(AccountUserSerializer(user).data)


class AccountActiveUpdateView(APIView):
    permission_classes = [IsAuthenticated, CanManageAccounts]

    @transaction.atomic
    def post(self, request, pk):
        user = get_object_or_404(User.objects.select_for_update(), pk=pk)
        if user.pk == request.user.pk:
            return Response(
                {"detail": "You cannot suspend or reactivate your own account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = AccountActiveUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        is_active = serializer.validated_data["is_active"]
        if user.is_superuser and not request.user.is_superuser:
            return Response(
                {"detail": "Only a Django superuser can change a superuser account status."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if user.is_superuser and user.is_active and not is_active and not User.objects.filter(
            is_superuser=True,
            is_active=True,
        ).exclude(pk=user.pk).exists():
            return Response(
                {"detail": "The last active Django superuser cannot be suspended."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if user.is_active == is_active:
            return Response(
                {"detail": "The account already has the requested status."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user.is_active = is_active
        user.save(update_fields=("is_active",))
        AccountAdministrationAudit.objects.create(
            event_type=(
                AccountAdministrationAudit.EventType.ACCOUNT_REACTIVATED
                if is_active
                else AccountAdministrationAudit.EventType.ACCOUNT_SUSPENDED
            ),
            actor=request.user,
            target_user=user,
            details={"notes": serializer.validated_data.get("notes", "")},
        )
        return Response(AccountUserSerializer(user).data)


class AccountAdministrationAuditListView(ListAPIView):
    permission_classes = [IsAuthenticated, CanManageAccounts]
    serializer_class = AccountAdministrationAuditSerializer
    queryset = AccountAdministrationAudit.objects.select_related(
        "actor",
        "target_user",
        "invitation",
    )
