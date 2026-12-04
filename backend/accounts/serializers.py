from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from rest_framework import serializers

from .models import AccountAdministrationAudit, AccountInvitation

User = get_user_model()


class RegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        validators=[validate_password],
        style={"input_type": "password"},
    )

    class Meta:
        model = User
        fields = ("username", "email", "first_name", "last_name", "password")

    def validate_email(self, value):
        email = value.strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return email

    def create(self, validated_data):
        return User.objects.create_user(
            **validated_data,
            role=User.Role.COMPLAINANT,
        )


class UserProfileSerializer(serializers.ModelSerializer):
    can_manage_accounts = serializers.SerializerMethodField()
    can_manage_system_administrators = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "can_manage_accounts",
            "can_manage_system_administrators",
        )
        read_only_fields = fields

    def get_can_manage_accounts(self, user):
        return user.is_superuser or user.role in {
            User.Role.SYSTEM_ADMINISTRATOR,
            User.Role.SECRETARY,
        }

    def get_can_manage_system_administrators(self, user):
        return user.is_superuser


class AccountInvitationSerializer(serializers.ModelSerializer):
    invited_by_name = serializers.CharField(source="invited_by.username", read_only=True)
    status = serializers.SerializerMethodField()

    class Meta:
        model = AccountInvitation
        fields = (
            "id",
            "email",
            "role",
            "first_name",
            "last_name",
            "invited_by_name",
            "created_at",
            "expires_at",
            "accepted_at",
            "revoked_at",
            "status",
        )
        read_only_fields = fields

    def get_status(self, invitation):
        if invitation.accepted_at:
            return "accepted"
        if invitation.revoked_at:
            return "revoked"
        if invitation.expires_at <= timezone.now():
            return "expired"
        return "pending"


class AccountInvitationCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    role = serializers.ChoiceField(choices=User.Role.choices)
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)

    def validate_email(self, value):
        email = value.strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("An account already exists for this email.")
        if AccountInvitation.objects.filter(
            email__iexact=email,
            accepted_at__isnull=True,
            revoked_at__isnull=True,
            expires_at__gt=timezone.now(),
        ).exists():
            raise serializers.ValidationError("A pending invitation already exists for this email.")
        return email

    def validate_role(self, value):
        request = self.context["request"]
        if value == User.Role.SYSTEM_ADMINISTRATOR and not request.user.is_superuser:
            raise serializers.ValidationError(
                "Only a Django superuser can invite a System Administrator."
            )
        return value


class AcceptAccountInvitationSerializer(serializers.Serializer):
    token = serializers.CharField()
    username = serializers.CharField(
        max_length=150,
        validators=User._meta.get_field("username").validators,
    )
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        candidate = User(username=attrs["username"], email=self.context["invitation"].email)
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": error.messages}) from error
        return attrs


class AccountRoleUpdateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=User.Role.choices)
    notes = serializers.CharField(max_length=1000, trim_whitespace=True)

    def validate_role(self, value):
        request = self.context["request"]
        if value == User.Role.SYSTEM_ADMINISTRATOR and not request.user.is_superuser:
            raise serializers.ValidationError(
                "Only a Django superuser can assign the System Administrator role."
            )
        return value


class AccountActiveUpdateSerializer(serializers.Serializer):
    is_active = serializers.BooleanField()
    notes = serializers.CharField(max_length=1000, trim_whitespace=True)


class AccountUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "is_active",
            "is_superuser",
            "date_joined",
        )
        read_only_fields = fields


class AccountAdministrationAuditSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.username", read_only=True)
    target_username = serializers.CharField(
        source="target_user.username",
        read_only=True,
        allow_null=True,
    )
    invitation_email = serializers.EmailField(
        source="invitation.email",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = AccountAdministrationAudit
        fields = (
            "id",
            "event_type",
            "actor_name",
            "target_username",
            "invitation_email",
            "details",
            "created_at",
        )
        read_only_fields = fields
