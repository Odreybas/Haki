from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import serializers

from .models import (
    AIReviewOutput,
    AssistantConversation,
    AssistantMessage,
    AdvocateProfile,
    Appeal,
    AuditLog,
    CaseAssignment,
    CommissionerDecision,
    ComplianceRecord,
    ComplainantProfile,
    Complaint,
    ComplaintStageHistory,
    CaseTask,
    Evidence,
    Investigation,
    Notice,
    ProposedAction,
    ReconciliationOffer,
    Referral,
    Settlement,
)
from .permissions import CASE_TEAM_ROLE_MAP

User = get_user_model()


class ComplainantProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)

    class Meta:
        model = ComplainantProfile
        fields = ("id", "username", "email", "phone", "identity_number", "address")


class AdvocateProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    user_id = serializers.PrimaryKeyRelatedField(
        source="user",
        queryset=User.objects.all(),
        write_only=True,
        required=False,
    )

    class Meta:
        model = AdvocateProfile
        fields = (
            "id",
            "user_id",
            "username",
            "email",
            "advocate_number",
            "firm_name",
            "phone",
            "address",
        )

    def validate_user(self, value):
        if value.role != User.Role.ADVOCATE:
            raise serializers.ValidationError("The selected account must have the advocate role.")
        return value


class StageHistorySerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.username", read_only=True)

    class Meta:
        model = ComplaintStageHistory
        fields = ("stage", "status", "action", "actor_name", "notes", "created_at")


class EvidenceSerializer(serializers.ModelSerializer):
    uploaded_by_name = serializers.CharField(source="uploaded_by.username", read_only=True)

    class Meta:
        model = Evidence
        fields = (
            "id",
            "file",
            "category",
            "description",
            "original_name",
            "uploaded_by_name",
            "created_at",
        )
        read_only_fields = ("id", "original_name", "uploaded_by_name", "created_at")

    def validate(self, attrs):
        file = attrs.get("file")
        if file and file.size > 10 * 1024 * 1024:
            raise serializers.ValidationError({"file": "Evidence files must not exceed 10 MB."})
        return attrs

    def create(self, validated_data):
        file = validated_data["file"]
        validated_data["original_name"] = file.name
        validated_data["uploaded_by"] = self.context["request"].user
        validated_data["complaint"] = self.context["complaint"]
        return super().create(validated_data)


class ComplaintCreateSerializer(serializers.ModelSerializer):
    advocate_number = serializers.CharField(required=False, allow_blank=True, write_only=True)

    class Meta:
        model = Complaint
        fields = ("reference", "title", "narrative", "advocate_number")
        read_only_fields = ("reference",)

    def validate_advocate_number(self, value):
        if value and not AdvocateProfile.objects.filter(advocate_number=value).exists():
            raise serializers.ValidationError("No advocate record exists with this number.")
        return value

    def create(self, validated_data):
        advocate_number = validated_data.pop("advocate_number", "")
        advocate = (
            AdvocateProfile.objects.filter(advocate_number=advocate_number).first()
            if advocate_number
            else None
        )
        complaint = Complaint.objects.create(
            complainant=self.context["request"].user,
            advocate=advocate,
            **validated_data,
        )
        ComplaintStageHistory.objects.create(
            complaint=complaint,
            stage="submitted",
            status=Complaint.Status.SUBMITTED,
            action="Complaint submitted",
            actor=complaint.complainant,
        )
        return complaint


class ComplaintSerializer(serializers.ModelSerializer):
    complainant_name = serializers.CharField(source="complainant.username", read_only=True)
    advocate_name = serializers.CharField(source="advocate.advocate_number", read_only=True)
    assigned_to_name = serializers.CharField(source="assigned_to.username", read_only=True)
    evidence = EvidenceSerializer(many=True, read_only=True)
    stage_history = StageHistorySerializer(many=True, read_only=True)

    class Meta:
        model = Complaint
        fields = (
            "id",
            "reference",
            "complainant_name",
            "advocate_name",
            "title",
            "narrative",
            "status",
            "handling_lane",
            "classification",
            "assigned_to_name",
            "assigned_at",
            "screened_at",
            "created_at",
            "updated_at",
            "evidence",
            "stage_history",
        )
        read_only_fields = fields


class ComplaintScreenSerializer(serializers.Serializer):
    handling_lane = serializers.ChoiceField(choices=Complaint.HandlingLane.choices)
    classification = serializers.CharField(required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)

    def update_complaint(self, complaint, officer):
        complaint.handling_lane = self.validated_data["handling_lane"]
        complaint.classification = self.validated_data.get("classification", "")
        complaint.status = Complaint.Status.SCREENED
        complaint.screened_by = officer
        complaint.screened_at = timezone.now()
        complaint.save(update_fields=[
            "handling_lane",
            "classification",
            "status",
            "screened_by",
            "screened_at",
            "updated_at",
        ])
        ComplaintStageHistory.objects.create(
            complaint=complaint,
            stage="screened",
            status=Complaint.Status.SCREENED,
            action="Complaint screened and classified",
            actor=officer,
            notes=self.validated_data.get("notes", ""),
        )
        return complaint


class ComplaintAssignSerializer(serializers.Serializer):
    assigned_to = serializers.PrimaryKeyRelatedField(queryset=User.objects.all())
    notes = serializers.CharField(required=False, allow_blank=True)

    def validate_assigned_to(self, value):
        if value.role != User.Role.ACC_OFFICER:
            raise serializers.ValidationError("Assigned user must be an ACC Officer.")
        return value

    def update_complaint(self, complaint, actor):
        officer = self.validated_data["assigned_to"]
        complaint.assigned_to = officer
        complaint.assigned_at = timezone.now()
        complaint.status = Complaint.Status.ASSIGNED
        complaint.save(update_fields=[
            "assigned_to",
            "assigned_at",
            "status",
            "updated_at",
        ])
        ComplaintStageHistory.objects.create(
            complaint=complaint,
            stage="assigned",
            status=Complaint.Status.ASSIGNED,
            action=f"Assigned to {officer.username}",
            actor=actor,
            notes=self.validated_data.get("notes", ""),
        )
        return complaint


class CaseAssignmentSerializer(serializers.ModelSerializer):
    assignee = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True),
        write_only=True,
    )
    assignee_name = serializers.CharField(source="assignee.username", read_only=True)
    assigned_by_name = serializers.CharField(source="assigned_by.username", read_only=True)
    ended_by_name = serializers.CharField(
        source="ended_by.username",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = CaseAssignment
        fields = (
            "id",
            "assignee",
            "assignee_name",
            "assignment_role",
            "assigned_by_name",
            "is_active",
            "notes",
            "assigned_at",
            "ended_by_name",
            "ended_at",
            "end_reason",
        )
        read_only_fields = (
            "id",
            "assignee_name",
            "assigned_by_name",
            "is_active",
            "assigned_at",
            "ended_by_name",
            "ended_at",
            "end_reason",
        )

    def validate(self, attrs):
        assignee = attrs["assignee"]
        assignment_role = attrs["assignment_role"]
        required_role = next(
            (
                role
                for role, mapped_assignment_role in CASE_TEAM_ROLE_MAP.items()
                if mapped_assignment_role == assignment_role
            ),
            None,
        )
        if required_role is None or assignee.role != required_role:
            raise serializers.ValidationError(
                {"assignee": "The selected account does not have the role required for this assignment."}
            )
        complaint = self.context["complaint"]
        if CaseAssignment.objects.filter(
            complaint=complaint,
            assignee=assignee,
            assignment_role=assignment_role,
            is_active=True,
        ).exists():
            raise serializers.ValidationError(
                {"assignee": "This user already has an active assignment of this type on the case."}
            )
        return attrs


class CaseAssignmentEndSerializer(serializers.Serializer):
    end_reason = serializers.CharField(allow_blank=False, trim_whitespace=True)


class AssignableStaffSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "username", "first_name", "last_name", "role")


class InvestigationSerializer(serializers.ModelSerializer):
    assigned_officer_name = serializers.CharField(
        source="assigned_officer.username",
        read_only=True,
    )

    class Meta:
        model = Investigation
        fields = (
            "id",
            "assigned_officer_name",
            "summary",
            "findings",
            "is_closed",
            "closed_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "assigned_officer_name", "closed_at", "created_at", "updated_at")


class NoticeSerializer(serializers.ModelSerializer):
    issued_by_name = serializers.CharField(source="issued_by.username", read_only=True)
    recipient_name = serializers.CharField(source="recipient.username", read_only=True)

    class Meta:
        model = Notice
        fields = (
            "id",
            "notice_type",
            "recipient",
            "recipient_name",
            "subject",
            "message",
            "due_at",
            "issued_by_name",
            "issued_at",
            "acknowledged_at",
        )
        read_only_fields = (
            "id",
            "recipient_name",
            "issued_by_name",
            "issued_at",
            "acknowledged_at",
        )

    def validate_recipient(self, value):
        if value.role not in {
            User.Role.COMPLAINANT,
            User.Role.ADVOCATE,
            User.Role.ACC_OFFICER,
            User.Role.COMMISSIONER,
            User.Role.SECRETARY,
        }:
            raise serializers.ValidationError("Recipient must be an active platform user.")
        return value


class ReconciliationOfferSerializer(serializers.ModelSerializer):
    offered_by_name = serializers.CharField(source="offered_by.username", read_only=True)

    class Meta:
        model = ReconciliationOffer
        fields = (
            "id",
            "offered_by_name",
            "amount",
            "terms",
            "status",
            "parent_offer",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "offered_by_name",
            "status",
            "created_at",
            "updated_at",
        )

    def validate_amount(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError("Offer amount cannot be negative.")
        return value

    def validate_terms(self, value):
        if not value.strip():
            raise serializers.ValidationError("Offer terms are required.")
        return value


class ReconciliationOfferStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=[
            ReconciliationOffer.Status.ACCEPTED,
            ReconciliationOffer.Status.REJECTED,
            ReconciliationOffer.Status.WITHDRAWN,
        ]
    )
    notes = serializers.CharField(required=False, allow_blank=True)


class SettlementSerializer(serializers.ModelSerializer):
    recorded_by_name = serializers.CharField(source="recorded_by.username", read_only=True)

    class Meta:
        model = Settlement
        fields = (
            "id",
            "offer",
            "status",
            "agreed_amount",
            "payment_reference",
            "payment_confirmed_at",
            "recorded_by_name",
            "notes",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "payment_confirmed_at",
            "recorded_by_name",
            "created_at",
            "updated_at",
        )

    def validate_agreed_amount(self, value):
        if value < 0:
            raise serializers.ValidationError("Agreed amount cannot be negative.")
        return value


class CommissionerDecisionSerializer(serializers.ModelSerializer):
    commissioner_name = serializers.CharField(source="commissioner.username", read_only=True)

    class Meta:
        model = CommissionerDecision
        fields = (
            "id",
            "commissioner_name",
            "decision_type",
            "reasons",
            "effective_at",
            "is_final",
            "approved_at",
            "created_at",
        )
        read_only_fields = (
            "id",
            "commissioner_name",
            "approved_at",
            "created_at",
        )

    def validate_reasons(self, value):
        if not value.strip():
            raise serializers.ValidationError("Decision reasons are required.")
        return value


class AppealSerializer(serializers.ModelSerializer):
    submitted_by_name = serializers.CharField(source="submitted_by.username", read_only=True)
    reviewed_by_name = serializers.CharField(source="reviewed_by.username", read_only=True)

    class Meta:
        model = Appeal
        fields = (
            "id",
            "submitted_by_name",
            "grounds",
            "status",
            "outcome_notes",
            "reviewed_by_name",
            "resolved_at",
            "created_at",
        )
        read_only_fields = (
            "id",
            "submitted_by_name",
            "status",
            "outcome_notes",
            "reviewed_by_name",
            "resolved_at",
            "created_at",
        )


class AppealReviewSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=[
            Appeal.Status.UPHELD,
            Appeal.Status.OVERTURNED,
            Appeal.Status.DISMISSED,
        ]
    )
    outcome_notes = serializers.CharField()

    def validate_outcome_notes(self, value):
        if not value.strip():
            raise serializers.ValidationError("Outcome notes are required.")
        return value


class ReferralSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.username", read_only=True)

    class Meta:
        model = Referral
        fields = (
            "id",
            "destination",
            "reason",
            "status",
            "created_by_name",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_by_name", "created_at", "updated_at")


class ComplianceRecordSerializer(serializers.ModelSerializer):
    recorded_by_name = serializers.CharField(source="recorded_by.username", read_only=True)

    class Meta:
        model = ComplianceRecord
        fields = (
            "id",
            "requirement",
            "status",
            "due_at",
            "notes",
            "recorded_by_name",
            "resolved_at",
            "created_at",
        )
        read_only_fields = (
            "id",
            "recorded_by_name",
            "resolved_at",
            "created_at",
        )


class AuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.username", read_only=True)

    class Meta:
        model = AuditLog
        fields = (
            "id",
            "actor_name",
            "action",
            "object_type",
            "object_id",
            "changes",
            "created_at",
        )


class AIReviewOutputSerializer(serializers.ModelSerializer):
    generated_by_name = serializers.CharField(source="generated_by.username", read_only=True)
    reviewed_by_name = serializers.CharField(
        source="reviewed_by.username",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = AIReviewOutput
        fields = (
            "id",
            "complaint",
            "output_type",
            "status",
            "provider",
            "model_name",
            "content",
            "source_snapshot",
            "source_references",
            "generated_by_name",
            "reviewed_by_name",
            "review_notes",
            "generated_at",
            "reviewed_at",
        )
        read_only_fields = (
            "id",
            "status",
            "provider",
            "generated_by_name",
            "reviewed_by_name",
            "review_notes",
            "generated_at",
            "reviewed_at",
        )


class AIReviewDecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(
        choices=[
            AIReviewOutput.Status.APPROVED,
            AIReviewOutput.Status.REJECTED,
        ]
    )
    review_notes = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        if attrs["decision"] == AIReviewOutput.Status.REJECTED:
            if not attrs.get("review_notes", "").strip():
                raise serializers.ValidationError({
                    "review_notes": "Notes are required when rejecting an AI output."
                })
        return attrs


class AssistantMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = AssistantMessage
        fields = (
            "id",
            "sender",
            "body",
            "content",
            "source_references",
            "created_at",
        )


class ProposedActionSerializer(serializers.ModelSerializer):
    reviewed_by_name = serializers.CharField(
        source="reviewed_by.username",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = ProposedAction
        fields = (
            "id",
            "kind",
            "title",
            "payload",
            "source_references",
            "status",
            "reviewed_by_name",
            "review_notes",
            "created_at",
            "reviewed_at",
        )


class CaseTaskSerializer(serializers.ModelSerializer):
    owner_name = serializers.CharField(source="owner.username", read_only=True)
    created_by_name = serializers.CharField(source="created_by.username", read_only=True)
    complaint_reference = serializers.CharField(source="complaint.reference", read_only=True)

    class Meta:
        model = CaseTask
        fields = (
            "id",
            "complaint",
            "complaint_reference",
            "title",
            "description",
            "owner",
            "owner_name",
            "due_at",
            "status",
            "created_by_name",
            "source_action",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "complaint",
            "complaint_reference",
            "owner",
            "owner_name",
            "created_by_name",
            "source_action",
            "created_at",
            "updated_at",
        )


class ProposedActionReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(
        choices=("accept", "edit", "reject")
    )
    payload = serializers.JSONField(required=False)
    review_notes = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        if attrs["decision"] == "edit" and not attrs.get("payload"):
            raise serializers.ValidationError(
                {"payload": "Provide the edited proposal payload."}
            )
        return attrs
