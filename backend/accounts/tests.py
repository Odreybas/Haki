import hashlib
from datetime import timedelta
from urllib.parse import urlparse, parse_qs

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIRequestFactory, APITestCase

from .models import AccountAdministrationAudit, AccountInvitation, User
from .permissions import (
    IsACCOfficer,
    IsAdvocate,
    IsComplainant,
    IsCommissioner,
    IsSecretary,
)

UserModel = get_user_model()


class AuthenticationApiTests(APITestCase):
    def test_registration_creates_complainant_even_if_privileged_role_is_submitted(self):
        response = self.client.post(
            "/api/auth/register/",
            {
                "username": "applicant",
                "email": "Applicant@Example.org",
                "password": "a-strong-unique-password-482!",
                "role": User.Role.COMMISSIONER,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        user = UserModel.objects.get(username="applicant")
        self.assertEqual(user.role, User.Role.COMPLAINANT)
        self.assertEqual(user.email, "applicant@example.org")
        self.assertTrue(user.check_password("a-strong-unique-password-482!"))
        self.assertNotIn("password", response.data)

    def test_current_user_requires_authentication_and_returns_role(self):
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 401)

        user = UserModel.objects.create_user(
            username="complainant",
            email="complainant@example.org",
            password="a-strong-unique-password-482!",
        )
        self.client.force_authenticate(user=user)
        response = self.client.get("/api/auth/me/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["role"], User.Role.COMPLAINANT)

    def test_jwt_token_endpoint_authenticates_registered_user(self):
        UserModel.objects.create_user(
            username="complainant",
            email="complainant@example.org",
            password="a-strong-unique-password-482!",
        )

        response = self.client.post(
            "/api/auth/token/",
            {"username": "complainant", "password": "a-strong-unique-password-482!"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

    def test_health_endpoint_is_public(self):
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"status": "ok"})

    def test_logout_blacklists_refresh_token(self):
        user = UserModel.objects.create_user(
            username="logout-user",
            email="logout@example.org",
            password="a-strong-unique-password-482!",
        )
        token_response = self.client.post(
            "/api/auth/token/",
            {"username": "logout-user", "password": "a-strong-unique-password-482!"},
            format="json",
        )
        refresh = token_response.data["refresh"]

        self.client.force_authenticate(user=user)
        logout_response = self.client.post(
            "/api/auth/logout/",
            {"refresh": refresh},
            format="json",
        )

        self.assertEqual(logout_response.status_code, 204)
        refresh_response = self.client.post(
            "/api/auth/token/refresh/",
            {"refresh": refresh},
            format="json",
        )
        self.assertEqual(refresh_response.status_code, 401)


class RolePermissionTests(APITestCase):
    def test_role_permissions_reject_other_authenticated_roles(self):
        user = UserModel(username="applicant", role=User.Role.COMPLAINANT)
        request = APIRequestFactory().get("/")
        request.user = user

        self.assertTrue(IsComplainant().has_permission(request, view=None))
        self.assertFalse(IsACCOfficer().has_permission(request, view=None))
        self.assertFalse(IsAdvocate().has_permission(request, view=None))
        self.assertFalse(IsCommissioner().has_permission(request, view=None))
        self.assertFalse(IsSecretary().has_permission(request, view=None))


class AccountInvitationApiTests(APITestCase):
    def setUp(self):
        self.admin = UserModel.objects.create_superuser(
            username="platform-root",
            email="platform-root@example.org",
            password="a-strong-unique-password-482!",
        )
        self.secretary = UserModel.objects.create_user(
            username="secretary-admin",
            email="secretary-admin@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.SECRETARY,
        )
        self.system_admin = UserModel.objects.create_user(
            username="system-admin",
            email="system-admin@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.SYSTEM_ADMINISTRATOR,
        )
        self.complainant = UserModel.objects.create_user(
            username="ordinary-user",
            email="ordinary-user@example.org",
            password="a-strong-unique-password-482!",
        )

    def create_invitation(self, actor=None, email="new-staff@example.org", role=User.Role.INTAKE_OFFICER):
        self.client.force_authenticate(actor or self.secretary)
        return self.client.post(
            "/api/auth/admin/invitations/",
            {"email": email, "role": role, "first_name": "New", "last_name": "Staff"},
            format="json",
        )

    def test_authorised_admin_can_create_manual_invite_without_storing_raw_token(self):
        response = self.create_invitation()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["delivery"], "manual_link")
        self.assertIn("accept-invitation#token=", response.data["accept_url"])
        invitation = AccountInvitation.objects.get()
        token = parse_qs(urlparse(response.data["accept_url"]).fragment)["token"][0]
        self.assertNotEqual(invitation.token_digest, token)
        self.assertEqual(len(invitation.token_digest), 64)
        self.assertEqual(invitation.role, User.Role.INTAKE_OFFICER)
        self.assertFalse(
            UserModel.objects.filter(email="new-staff@example.org").exists()
        )
        self.assertTrue(
            AccountAdministrationAudit.objects.filter(
                event_type=AccountAdministrationAudit.EventType.INVITATION_CREATED,
                actor=self.secretary,
                invitation=invitation,
            ).exists()
        )

    def test_only_account_managers_can_create_invitations(self):
        self.client.force_authenticate(self.complainant)
        denied = self.client.post(
            "/api/auth/admin/invitations/",
            {"email": "new@example.org", "role": User.Role.ADVOCATE},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

        self.client.force_authenticate(self.system_admin)
        allowed = self.client.post(
            "/api/auth/admin/invitations/",
            {"email": "new@example.org", "role": User.Role.ADVOCATE},
            format="json",
        )
        self.assertEqual(allowed.status_code, 201)

    def test_only_django_superuser_can_invite_system_administrator(self):
        denied = self.create_invitation(
            self.secretary,
            email="new-admin@example.org",
            role=User.Role.SYSTEM_ADMINISTRATOR,
        )
        self.assertEqual(denied.status_code, 400)

        allowed = self.create_invitation(
            self.admin,
            email="new-admin@example.org",
            role=User.Role.SYSTEM_ADMINISTRATOR,
        )
        self.assertEqual(allowed.status_code, 201)

    def test_invitation_acceptance_activates_role_and_is_one_time(self):
        created = self.create_invitation()
        token = parse_qs(urlparse(created.data["accept_url"]).fragment)["token"][0]
        accepted = self.client.post(
            "/api/auth/invitations/accept/",
            {
                "token": token,
                "username": "new-staff",
                "password": "a-different-strong-password-846!",
            },
            format="json",
        )

        self.assertEqual(accepted.status_code, 201)
        created_user = UserModel.objects.get(username="new-staff")
        self.assertEqual(created_user.role, User.Role.INTAKE_OFFICER)
        self.assertEqual(created_user.email, "new-staff@example.org")
        self.assertEqual(created_user.first_name, "New")
        self.assertTrue(created_user.check_password("a-different-strong-password-846!"))
        invitation = AccountInvitation.objects.get()
        self.assertEqual(invitation.accepted_user, created_user)
        self.assertIsNotNone(invitation.accepted_at)

        replay = self.client.post(
            "/api/auth/invitations/accept/",
            {
                "token": token,
                "username": "another-name",
                "password": "a-different-strong-password-846!",
            },
            format="json",
        )
        self.assertEqual(replay.status_code, 400)

    def test_invitation_rejects_weak_passwords(self):
        created = self.create_invitation()
        token = parse_qs(urlparse(created.data["accept_url"]).fragment)["token"][0]
        response = self.client.post(
            "/api/auth/invitations/accept/",
            {"token": token, "username": "new-staff", "password": "password"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.data)

    def test_expired_and_revoked_invites_cannot_be_accepted(self):
        expired = AccountInvitation.objects.create(
            email="expired@example.org",
            role=User.Role.ADVOCATE,
            token_digest="1" * 64,
            invited_by=self.secretary,
            expires_at=timezone.now() - timedelta(seconds=1),
        )
        revoked = AccountInvitation.objects.create(
            email="revoked@example.org",
            role=User.Role.ADVOCATE,
            token_digest="2" * 64,
            invited_by=self.secretary,
            expires_at=timezone.now() + timedelta(hours=1),
            revoked_at=timezone.now(),
        )
        for token in ("expired-token", "revoked-token"):
            digest = hashlib.sha256(token.encode()).hexdigest()
            invitation = expired if token == "expired-token" else revoked
            invitation.token_digest = digest
            invitation.save(update_fields=("token_digest",))
            response = self.client.post(
                "/api/auth/invitations/accept/",
                {
                    "token": token,
                    "username": f"user-{token}",
                    "password": "a-different-strong-password-846!",
                },
                format="json",
            )
            self.assertEqual(response.status_code, 400)

    def test_role_changes_and_account_suspension_are_audited(self):
        self.client.force_authenticate(self.secretary)
        changed = self.client.post(
            f"/api/auth/admin/users/{self.complainant.id}/role/",
            {
                "role": User.Role.ADVOCATE,
                "notes": "Verified advocate account.",
            },
            format="json",
        )
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(changed.data["role"], User.Role.ADVOCATE)
        self.assertTrue(
            AccountAdministrationAudit.objects.filter(
                event_type=AccountAdministrationAudit.EventType.ROLE_CHANGED,
                target_user=self.complainant,
            ).exists()
        )

        suspended = self.client.post(
            f"/api/auth/admin/users/{self.complainant.id}/active/",
            {"is_active": False, "notes": "Account review requested."},
            format="json",
        )
        self.assertEqual(suspended.status_code, 200)
        self.complainant.refresh_from_db()
        self.assertFalse(self.complainant.is_active)
        self.assertTrue(
            AccountAdministrationAudit.objects.filter(
                event_type=AccountAdministrationAudit.EventType.ACCOUNT_SUSPENDED,
                target_user=self.complainant,
            ).exists()
        )

    def test_secretary_cannot_grant_or_change_system_administrator_role(self):
        other_user = UserModel.objects.create_user(
            username="other-admin",
            email="other-admin@example.org",
            password="a-strong-unique-password-482!",
        )
        self.client.force_authenticate(self.secretary)
        assign_system_role = self.client.post(
            f"/api/auth/admin/users/{other_user.id}/role/",
            {"role": User.Role.SYSTEM_ADMINISTRATOR},
            format="json",
        )
        self.assertEqual(assign_system_role.status_code, 400)

        change_existing_system_admin = self.client.post(
            f"/api/auth/admin/users/{self.system_admin.id}/role/",
            {"role": User.Role.ADVOCATE},
            format="json",
        )
        self.assertEqual(change_existing_system_admin.status_code, 403)
