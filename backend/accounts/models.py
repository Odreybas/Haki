from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    class Role(models.TextChoices):
        COMPLAINANT = "complainant", "Complainant"
        ADVOCATE = "advocate", "Advocate"
        ACC_OFFICER = "acc_officer", "ACC Officer"
        INTAKE_OFFICER = "intake_officer", "Intake Officer"
        INVESTIGATING_OFFICER = "investigating_officer", "Investigating Officer"
        MEDIATOR = "mediator", "Mediator / Reconciliation Officer"
        LEGAL_OFFICER = "legal_officer", "Legal / Prosecuting Officer"
        COMMISSIONER = "commissioner", "Commissioner"
        SECRETARY = "secretary", "Secretary / ACC Administrator"
        SYSTEM_ADMINISTRATOR = "system_administrator", "System Administrator"
        OVERSIGHT_READER = "oversight_reader", "Oversight Reader"

    email = models.EmailField(unique=True)
    role = models.CharField(
        max_length=32,
        choices=Role.choices,
        default=Role.COMPLAINANT,
    )

    def __str__(self):
        return self.username


class AccountInvitation(models.Model):
    email = models.EmailField()
    role = models.CharField(max_length=32, choices=User.Role.choices)
    first_name = models.CharField(max_length=150, blank=True)
    last_name = models.CharField(max_length=150, blank=True)
    token_digest = models.CharField(max_length=64, unique=True)
    invited_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="sent_account_invitations",
    )
    accepted_user = models.OneToOneField(
        User,
        on_delete=models.PROTECT,
        related_name="account_invitation",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def is_pending(self):
        return (
            self.accepted_at is None
            and self.revoked_at is None
            and self.expires_at > timezone.now()
        )


class AccountAdministrationAudit(models.Model):
    class EventType(models.TextChoices):
        INVITATION_CREATED = "invitation_created", "Invitation created"
        INVITATION_REVOKED = "invitation_revoked", "Invitation revoked"
        ACCOUNT_ACTIVATED = "account_activated", "Account activated"
        ROLE_CHANGED = "role_changed", "Role changed"
        ACCOUNT_SUSPENDED = "account_suspended", "Account suspended"
        ACCOUNT_REACTIVATED = "account_reactivated", "Account reactivated"

    event_type = models.CharField(max_length=32, choices=EventType.choices)
    actor = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="account_admin_actions",
    )
    target_user = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="account_admin_events",
        null=True,
        blank=True,
    )
    invitation = models.ForeignKey(
        AccountInvitation,
        on_delete=models.PROTECT,
        related_name="audit_events",
        null=True,
        blank=True,
    )
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
