from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.db.models import Count, Q
from datetime import datetime
from django.db import IntegrityError, transaction
from rest_framework import generics, serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from accounts.permissions import IsACCOfficer, IsAdvocate, IsComplainant
from accounts.permissions import IsCommissioner, IsSecretary

from .models import (
    AIReviewOutput,
    AssistantConversation,
    AssistantMessage,
    CaseAssignment,
    CaseTask,
    AdvocateProfile,
    Appeal,
    AuditLog,
    CommissionerDecision,
    ComplianceRecord,
    ComplainantProfile,
    Complaint,
    ComplaintStageHistory,
    Investigation,
    Notice,
    ProposedAction,
    ReconciliationOffer,
    Referral,
    Settlement,
    record_audit,
)
from .permissions import (
    CASE_TEAM_ROLES,
    CanManageCaseAssignments,
    IsCaseOperationsPrivileged,
    IsInstitutionalReportingUser,
    IsComplainantOwner,
    user_can_access_complaint,
)
from .ai import build_mock_ai_output
from .assistant import answer_case_question
from .serializers import (
    AdvocateProfileSerializer,
    ComplainantProfileSerializer,
    ComplaintAssignSerializer,
    CaseAssignmentSerializer,
    CaseAssignmentEndSerializer,
    AssignableStaffSerializer,
    ComplaintCreateSerializer,
    ComplaintScreenSerializer,
    ComplaintSerializer,
    EvidenceSerializer,
    AppealReviewSerializer,
    AppealSerializer,
    AuditLogSerializer,
    CommissionerDecisionSerializer,
    ComplianceRecordSerializer,
    InvestigationSerializer,
    NoticeSerializer,
    ReconciliationOfferSerializer,
    ReconciliationOfferStatusSerializer,
    ReferralSerializer,
    SettlementSerializer,
    AIReviewDecisionSerializer,
    AIReviewOutputSerializer,
    AssistantMessageSerializer,
    CaseTaskSerializer,
    ProposedActionReviewSerializer,
    ProposedActionSerializer,
)


class ComplainantProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = ComplainantProfileSerializer
    permission_classes = [IsAuthenticated, IsComplainant]

    def get_object(self):
        profile, _ = ComplainantProfile.objects.get_or_create(user=self.request.user)
        return profile


class AdvocateProfileListCreateView(generics.ListCreateAPIView):
    serializer_class = AdvocateProfileSerializer
    permission_classes = [IsAuthenticated, IsACCOfficer]
    queryset = AdvocateProfile.objects.select_related("user").all()

    def perform_create(self, serializer):
        user = serializer.validated_data["user"]
        if user.role != User.Role.ADVOCATE:
            raise serializers.ValidationError({"user": "The selected account must have the advocate role."})
        if AdvocateProfile.objects.filter(user=user).exists():
            raise serializers.ValidationError({"user": "This user already has an advocate record."})
        serializer.save()


class AdvocateProfileMeView(generics.RetrieveUpdateAPIView):
    serializer_class = AdvocateProfileSerializer
    permission_classes = [IsAuthenticated, IsAdvocate]

    def get_object(self):
        profile, _ = AdvocateProfile.objects.get_or_create(
            user=self.request.user,
            defaults={"advocate_number": f"PENDING-{self.request.user.pk}"},
        )
        return profile


class ComplaintListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return ComplaintCreateSerializer
        return ComplaintSerializer

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsComplainant()]
        return [IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        queryset = Complaint.objects.select_related(
            "complainant",
            "advocate",
            "advocate__user",
            "assigned_to",
            "screened_by",
        ).prefetch_related("evidence", "stage_history")
        if user.role == User.Role.COMPLAINANT:
            return queryset.filter(complainant=user)
        if user.role == User.Role.ADVOCATE:
            profile = getattr(user, "advocate_profile", None)
            return queryset.filter(advocate=profile) if profile else queryset.none()
        if user.role in {
            User.Role.ACC_OFFICER,
            User.Role.COMMISSIONER,
            User.Role.SECRETARY,
        }:
            return queryset
        if user.role in CASE_TEAM_ROLES:
            return queryset.filter(
                case_assignments__assignee=user,
                case_assignments__is_active=True,
            ).distinct()
        return queryset.none()


class ComplaintDetailView(generics.RetrieveAPIView):
    serializer_class = ComplaintSerializer
    permission_classes = [IsAuthenticated, IsComplainantOwner]

    def get_queryset(self):
        user = self.request.user
        queryset = Complaint.objects.select_related(
            "complainant",
            "advocate",
            "advocate__user",
            "assigned_to",
        ).prefetch_related("evidence", "stage_history")
        if user.role == User.Role.COMPLAINANT:
            return queryset.filter(complainant=user)
        if user.role == User.Role.ADVOCATE:
            profile = getattr(user, "advocate_profile", None)
            return queryset.filter(advocate=profile) if profile else queryset.none()
        if user.role in {
            User.Role.ACC_OFFICER,
            User.Role.COMMISSIONER,
            User.Role.SECRETARY,
        }:
            return queryset
        if user.role in CASE_TEAM_ROLES:
            return queryset.filter(
                case_assignments__assignee=user,
                case_assignments__is_active=True,
            ).distinct()
        return queryset.none()


class ComplaintScreenView(APIView):
    permission_classes = [IsAuthenticated, IsACCOfficer]

    def post(self, request, pk):
        complaint = get_object_or_404(Complaint, pk=pk)
        serializer = ComplaintScreenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.update_complaint(complaint, request.user)
        return Response(ComplaintSerializer(complaint).data, status=status.HTTP_200_OK)


class ComplaintAssignView(APIView):
    permission_classes = [IsAuthenticated, IsACCOfficer]

    def post(self, request, pk):
        complaint = get_object_or_404(Complaint, pk=pk)
        serializer = ComplaintAssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.update_complaint(complaint, request.user)
        return Response(ComplaintSerializer(complaint).data, status=status.HTTP_200_OK)


class CaseAssignmentListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), CanManageCaseAssignments()]
        return [IsAuthenticated()]

    def get(self, request, pk):
        complaint = get_object_or_404(Complaint, pk=pk)
        if not user_can_access_complaint(request.user, complaint):
            from rest_framework.exceptions import NotFound
            raise NotFound()
        assignments = complaint.case_assignments.select_related(
            "assignee",
            "assigned_by",
            "ended_by",
        )
        return Response(CaseAssignmentSerializer(assignments, many=True).data)

    @transaction.atomic
    def post(self, request, pk):
        complaint = get_object_or_404(Complaint, pk=pk)
        serializer = CaseAssignmentSerializer(
            data=request.data,
            context={"request": request, "complaint": complaint},
        )
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                assignment = serializer.save(
                    complaint=complaint,
                    assigned_by=request.user,
                )
        except IntegrityError:
            return Response(
                {"assignee": "This user already has an active assignment of this type on the case."},
                status=status.HTTP_409_CONFLICT,
            )
        record_audit(
            complaint,
            request.user,
            "case.assignment_created",
            assignment,
            {
                "assignee_id": assignment.assignee_id,
                "assignment_role": assignment.assignment_role,
                "notes": assignment.notes,
            },
        )
        return Response(
            CaseAssignmentSerializer(assignment).data,
            status=status.HTTP_201_CREATED,
        )


class CaseAssignmentEndView(APIView):
    permission_classes = [IsAuthenticated, CanManageCaseAssignments]

    @transaction.atomic
    def post(self, request, pk, assignment_id):
        complaint = get_object_or_404(Complaint, pk=pk)
        assignment = get_object_or_404(
            CaseAssignment.objects.select_related("assignee"),
            pk=assignment_id,
            complaint=complaint,
        )
        if not assignment.is_active:
            return Response(
                {"detail": "This assignment has already ended."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = CaseAssignmentEndSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        end_reason = serializer.validated_data["end_reason"]
        assignment.is_active = False
        assignment.ended_by = request.user
        assignment.ended_at = timezone.now()
        assignment.end_reason = end_reason.strip()
        assignment.save(
            update_fields=("is_active", "ended_by", "ended_at", "end_reason")
        )
        record_audit(
            complaint,
            request.user,
            "case.assignment_ended",
            assignment,
            {
                "assignee_id": assignment.assignee_id,
                "assignment_role": assignment.assignment_role,
                "end_reason": assignment.end_reason,
            },
        )
        return Response(CaseAssignmentSerializer(assignment).data)


class AssignableStaffListView(APIView):
    permission_classes = [IsAuthenticated, CanManageCaseAssignments]

    def get(self, request):
        staff = User.objects.filter(
            is_active=True,
            role__in=CASE_TEAM_ROLES,
        ).order_by("last_name", "first_name", "username")
        return Response(AssignableStaffSerializer(staff, many=True).data)


class EvidenceUploadView(generics.CreateAPIView):
    serializer_class = EvidenceSerializer
    permission_classes = [IsAuthenticated, IsComplainantOwner]

    def get_complaint(self):
        return get_object_or_404(Complaint, pk=self.kwargs["pk"])

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["complaint"] = self.get_complaint()
        return context

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.check_object_permissions(request, self.get_complaint())


class InvestigationView(APIView):
    permission_classes = [IsAuthenticated]

    def get_permission_for_complainant(self, request, complaint):
        return (
            request.user.role in {
                User.Role.ACC_OFFICER,
                User.Role.COMMISSIONER,
                User.Role.SECRETARY,
            }
            or complaint.assigned_to_id == request.user.id
            or (
                request.user.role == User.Role.INVESTIGATING_OFFICER
                and complaint.case_assignments.filter(
                    assignee=request.user,
                    assignment_role=CaseAssignment.AssignmentRole.INVESTIGATION,
                    is_active=True,
                ).exists()
            )
        )

    def get_or_create_investigation(self, complaint, request):
        investigation, _ = Investigation.objects.get_or_create(
            complaint=complaint,
            defaults={
                "assigned_officer": complaint.assigned_to or request.user,
            },
        )
        return investigation

    def get(self, request, pk):
        complaint = get_object_or_404(Complaint, pk=pk)
        if not self.get_permission_for_complainant(request, complaint):
            return Response(
                {"detail": "You do not have permission to view this investigation."},
                status=status.HTTP_403_FORBIDDEN,
            )
        investigation = self.get_or_create_investigation(complaint, request)
        return Response(InvestigationSerializer(investigation).data)

    def patch(self, request, pk):
        complaint = get_object_or_404(Complaint, pk=pk)
        if request.user.role not in {
            User.Role.ACC_OFFICER,
            User.Role.INVESTIGATING_OFFICER,
        } or (
            request.user.role == User.Role.INVESTIGATING_OFFICER
            and not complaint.case_assignments.filter(
                assignee=request.user,
                assignment_role=CaseAssignment.AssignmentRole.INVESTIGATION,
                is_active=True,
            ).exists()
        ):
            return Response(
                {"detail": "An assigned investigator or ACC Officer can update an investigation."},
                status=status.HTTP_403_FORBIDDEN,
            )
        investigation = self.get_or_create_investigation(complaint, request)
        serializer = InvestigationSerializer(investigation, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        old_values = {
            "summary": investigation.summary,
            "findings": investigation.findings,
        }
        investigation = serializer.save()
        if serializer.validated_data.get("is_closed"):
            investigation.is_closed = True
            investigation.closed_by = request.user
            investigation.closed_at = timezone.now()
            investigation.save(update_fields=["is_closed", "closed_by", "closed_at", "updated_at"])
        record_audit(
            complaint,
            request.user,
            "investigation.updated",
            investigation,
            {"before": old_values, "after": serializer.validated_data},
        )
        ComplaintStageHistory.objects.create(
            complaint=complaint,
            stage="investigation",
            status=Complaint.Status.INVESTIGATION,
            action="Investigation updated",
            actor=request.user,
            notes=str(serializer.validated_data),
        )
        complaint.status = Complaint.Status.INVESTIGATION
        complaint.save(update_fields=["status", "updated_at"])
        return Response(InvestigationSerializer(investigation).data)


class NoticeListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        return NoticeSerializer

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsACCOfficer()]
        return [IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        if user.role in {
            User.Role.ACC_OFFICER,
            User.Role.SECRETARY,
            User.Role.COMMISSIONER,
        }:
            return Notice.objects.select_related(
                "complaint",
                "recipient",
                "issued_by",
            ).all()
        if user.role == User.Role.COMPLAINANT:
            return Notice.objects.filter(recipient=user).select_related(
                "complaint",
                "recipient",
                "issued_by",
            )
        if user.role == User.Role.ADVOCATE:
            return Notice.objects.filter(recipient=user).select_related(
                "complaint",
                "recipient",
                "issued_by",
            )
        return Notice.objects.none()

    def perform_create(self, serializer):
        complaint = get_object_or_404(Complaint, pk=self.kwargs["pk"])
        notice = serializer.save(complaint=complaint, issued_by=self.request.user)
        record_audit(
            complaint,
            self.request.user,
            "notice.issued",
            notice,
            {
                "recipient": notice.recipient_id,
                "notice_type": notice.notice_type,
                "subject": notice.subject,
            },
        )


class NoticeAcknowledgeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        notice = get_object_or_404(Notice, pk=pk)
        if notice.recipient_id != request.user.id:
            return Response(
                {"detail": "Only the notice recipient may acknowledge this notice."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if notice.acknowledged_at:
            return Response(NoticeSerializer(notice).data)
        notice.acknowledged_at = timezone.now()
        notice.save(update_fields=["acknowledged_at"])
        record_audit(
            notice.complaint,
            request.user,
            "notice.acknowledged",
            notice,
            {"acknowledged_at": notice.acknowledged_at.isoformat()},
        )
        return Response(NoticeSerializer(notice).data)


class ReconciliationOfferListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ReconciliationOfferSerializer

    def get_queryset(self):
        return ReconciliationOffer.objects.filter(
            complaint_id=self.kwargs["pk"]
        ).select_related("offered_by", "parent_offer")

    def create(self, request, *args, **kwargs):
        complaint = get_object_or_404(Complaint, pk=self.kwargs["pk"])
        profile = getattr(request.user, "advocate_profile", None)
        if request.user.role not in {
            User.Role.COMPLAINANT,
            User.Role.ADVOCATE,
            User.Role.ACC_OFFICER,
        }:
            return Response(
                {"detail": "Your role cannot submit reconciliation offers."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if request.user.role == User.Role.COMPLAINANT and complaint.complainant_id != request.user.id:
            return Response(
                {"detail": "You can only offer terms for your own complaint."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if request.user.role == User.Role.ADVOCATE and (
            profile is None or complaint.advocate_id != profile.id
        ):
            return Response(
                {"detail": "You can only offer terms for a linked complaint."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        offer = serializer.save(
            complaint=complaint,
            offered_by=request.user,
        )
        complaint.status = Complaint.Status.RECONCILIATION
        complaint.save(update_fields=["status", "updated_at"])
        record_audit(
            complaint,
            request.user,
            "reconciliation.offer_created",
            offer,
            {"amount": str(offer.amount) if offer.amount is not None else None},
        )
        return Response(ReconciliationOfferSerializer(offer).data, status=status.HTTP_201_CREATED)


class ReconciliationOfferStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk, offer_id):
        complaint = get_object_or_404(Complaint, pk=pk)
        offer = get_object_or_404(ReconciliationOffer, pk=offer_id, complaint=complaint)
        if offer.offered_by_id == request.user.id:
            if request.data.get("status") != ReconciliationOffer.Status.WITHDRAWN:
                return Response(
                    {"detail": "An offer owner may only withdraw their offer."},
                    status=status.HTTP_403_FORBIDDEN,
                )
        elif request.user.role not in {
            User.Role.COMPLAINANT,
            User.Role.ADVOCATE,
            User.Role.ACC_OFFICER,
        }:
            return Response(
                {"detail": "Your role cannot update this offer."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = ReconciliationOfferStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        old_status = offer.status
        offer.status = serializer.validated_data["status"]
        offer.save(update_fields=["status", "updated_at"])
        record_audit(
            complaint,
            request.user,
            "reconciliation.offer_status_updated",
            offer,
            {
                "before": old_status,
                "after": offer.status,
                "notes": serializer.validated_data.get("notes", ""),
            },
        )
        return Response(ReconciliationOfferSerializer(offer).data)


class SettlementView(APIView):
    permission_classes = [IsAuthenticated, IsACCOfficer]

    def get(self, request, pk):
        complaint = get_object_or_404(Complaint, pk=pk)
        settlement = getattr(complaint, "settlement", None)
        if not settlement:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(SettlementSerializer(settlement).data)

    def post(self, request, pk):
        complaint = get_object_or_404(Complaint, pk=pk)
        if hasattr(complaint, "settlement"):
            return Response(
                {"detail": "A settlement is already recorded for this complaint."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = SettlementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        offer = serializer.validated_data["offer"]
        if offer.complaint_id != complaint.id:
            return Response(
                {"detail": "The accepted offer must belong to this complaint."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if offer.status != ReconciliationOffer.Status.ACCEPTED:
            return Response(
                {"detail": "A settlement requires an accepted reconciliation offer."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        settlement = serializer.save(
            complaint=complaint,
            recorded_by=request.user,
        )
        record_audit(
            complaint,
            request.user,
            "settlement.recorded",
            settlement,
            {"status": settlement.status, "agreed_amount": str(settlement.agreed_amount)},
        )
        ComplaintStageHistory.objects.create(
            complaint=complaint,
            stage="reconciliation",
            status=Complaint.Status.RECONCILIATION,
            action="Settlement recorded",
            actor=request.user,
            notes=settlement.notes,
        )
        return Response(SettlementSerializer(settlement).data, status=status.HTTP_201_CREATED)

    def patch(self, request, pk):
        complaint = get_object_or_404(Complaint, pk=pk)
        settlement = getattr(complaint, "settlement", None)
        if not settlement:
            return Response(status=status.HTTP_404_NOT_FOUND)
        old_status = settlement.status
        serializer = SettlementSerializer(settlement, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        settlement = serializer.save()
        if settlement.status == Settlement.Status.COMPLETED:
            settlement.payment_confirmed_at = timezone.now()
            settlement.save(update_fields=["payment_confirmed_at", "updated_at"])
            complaint.status = Complaint.Status.CLOSED
            complaint.save(update_fields=["status", "updated_at"])
        record_audit(
            complaint,
            request.user,
            "settlement.updated",
            settlement,
            {"before": old_status, "after": settlement.status},
        )
        return Response(SettlementSerializer(settlement).data)


class CommissionerDecisionView(APIView):
    permission_classes = [IsAuthenticated, IsCommissioner]

    def get(self, request, pk):
        complaint = get_object_or_404(Complaint, pk=pk)
        decision = getattr(complaint, "decision", None)
        if not decision:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return Response(CommissionerDecisionSerializer(decision).data)

    def post(self, request, pk):
        complaint = get_object_or_404(Complaint, pk=pk)
        if hasattr(complaint, "decision"):
            return Response(
                {"detail": "A commissioner decision already exists for this complaint."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = CommissionerDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        decision = serializer.save(
            complaint=complaint,
            commissioner=request.user,
            approved_at=timezone.now(),
        )
        complaint.status = Complaint.Status.DECISION
        complaint.save(update_fields=["status", "updated_at"])
        record_audit(
            complaint,
            request.user,
            "commissioner.decision_approved",
            decision,
            {
                "decision_type": decision.decision_type,
                "is_final": decision.is_final,
            },
        )
        ComplaintStageHistory.objects.create(
            complaint=complaint,
            stage="decision",
            status=Complaint.Status.DECISION,
            action="Commissioner decision approved",
            actor=request.user,
            notes=decision.reasons,
        )
        return Response(
            CommissionerDecisionSerializer(decision).data,
            status=status.HTTP_201_CREATED,
        )


class AppealListCreateView(generics.ListCreateAPIView):
    serializer_class = AppealSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        complaint = get_object_or_404(Complaint, pk=self.kwargs["pk"])
        if user.role == User.Role.COMPLAINANT:
            if complaint.complainant_id != user.id:
                return Appeal.objects.none()
        elif user.role == User.Role.ADVOCATE:
            profile = getattr(user, "advocate_profile", None)
            if profile is None or complaint.advocate_id != profile.id:
                return Appeal.objects.none()
        elif user.role not in {
            User.Role.ACC_OFFICER,
            User.Role.COMMISSIONER,
            User.Role.SECRETARY,
        }:
            return Appeal.objects.none()
        return Appeal.objects.filter(complaint=complaint).select_related(
            "submitted_by",
            "reviewed_by",
        )

    def perform_create(self, serializer):
        complaint = get_object_or_404(Complaint, pk=self.kwargs["pk"])
        if self.request.user.role not in {
            User.Role.COMPLAINANT,
            User.Role.ADVOCATE,
        }:
            raise serializers.ValidationError(
                {"detail": "Only a complainant or advocate may submit an appeal."}
            )
        profile = getattr(self.request.user, "advocate_profile", None)
        if self.request.user.role == User.Role.COMPLAINANT:
            if complaint.complainant_id != self.request.user.id:
                raise serializers.ValidationError(
                    {"detail": "You may only appeal your own complaint."}
                )
        if self.request.user.role == User.Role.ADVOCATE:
            if profile is None or complaint.advocate_id != profile.id:
                raise serializers.ValidationError(
                    {"detail": "You may only appeal a linked complaint."}
                )
        appeal = serializer.save(
            complaint=complaint,
            submitted_by=self.request.user,
        )
        record_audit(
            complaint,
            self.request.user,
            "appeal.submitted",
            appeal,
            {"grounds": appeal.grounds},
        )


class AppealReviewView(APIView):
    permission_classes = [IsAuthenticated, IsCommissioner]

    def post(self, request, pk, appeal_id):
        complaint = get_object_or_404(Complaint, pk=pk)
        appeal = get_object_or_404(Appeal, pk=appeal_id, complaint=complaint)
        serializer = AppealReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        appeal.status = serializer.validated_data["status"]
        appeal.outcome_notes = serializer.validated_data["outcome_notes"]
        appeal.reviewed_by = request.user
        appeal.resolved_at = timezone.now()
        appeal.save(
            update_fields=[
                "status",
                "outcome_notes",
                "reviewed_by",
                "resolved_at",
            ]
        )
        record_audit(
            complaint,
            request.user,
            "appeal.reviewed",
            appeal,
            {
                "status": appeal.status,
                "outcome_notes": appeal.outcome_notes,
            },
        )
        return Response(AppealSerializer(appeal).data)


class ReferralListCreateView(generics.ListCreateAPIView):
    serializer_class = ReferralSerializer
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method == "POST":
            return [
                IsAuthenticated(),
                IsCaseOperationsPrivileged(),
            ]
        return [IsAuthenticated()]

    def get_queryset(self):
        return Referral.objects.filter(
            complaint_id=self.kwargs["pk"]
        ).select_related("created_by")

    def perform_create(self, serializer):
        complaint = get_object_or_404(Complaint, pk=self.kwargs["pk"])
        referral = serializer.save(
            complaint=complaint,
            created_by=self.request.user,
        )
        record_audit(
            complaint,
            self.request.user,
            "referral.created",
            referral,
            {
                "destination": referral.destination,
                "reason": referral.reason,
            },
        )


class ComplianceListCreateView(generics.ListCreateAPIView):
    serializer_class = ComplianceRecordSerializer
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method == "POST":
            return [
                IsAuthenticated(),
                IsCaseOperationsPrivileged(),
            ]
        return [IsAuthenticated()]

    def get_queryset(self):
        return ComplianceRecord.objects.filter(
            complaint_id=self.kwargs["pk"]
        ).select_related("recorded_by")

    def perform_create(self, serializer):
        complaint = get_object_or_404(Complaint, pk=self.kwargs["pk"])
        record = serializer.save(
            complaint=complaint,
            recorded_by=self.request.user,
        )
        record_audit(
            complaint,
            self.request.user,
            "compliance.recorded",
            record,
            {"status": record.status, "requirement": record.requirement},
        )


class AuditLogListView(generics.ListAPIView):
    serializer_class = AuditLogSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if self.request.user.role not in {
            User.Role.ACC_OFFICER,
            User.Role.COMMISSIONER,
            User.Role.SECRETARY,
        }:
            return AuditLog.objects.none()
        return AuditLog.objects.filter(
            complaint_id=self.kwargs["pk"]
        ).select_related("actor")


class AIReviewOutputListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = AIReviewOutputSerializer

    def get_queryset(self):
        user = self.request.user
        if user.role not in {
            User.Role.ACC_OFFICER,
            User.Role.COMMISSIONER,
            User.Role.SECRETARY,
        }:
            return AIReviewOutput.objects.none()
        queryset = AIReviewOutput.objects.select_related(
            "complaint",
            "generated_by",
            "reviewed_by",
        )
        complaint_id = self.kwargs.get("pk")
        if complaint_id:
            queryset = queryset.filter(complaint_id=complaint_id)
        return queryset

    def create(self, request, *args, **kwargs):
        if request.user.role not in {
            User.Role.ACC_OFFICER,
            User.Role.COMMISSIONER,
            User.Role.SECRETARY,
        }:
            return Response(
                {"detail": "Only authorised institutional staff may generate AI review outputs."},
                status=status.HTTP_403_FORBIDDEN,
            )
        complaint = get_object_or_404(
            Complaint.objects.prefetch_related("evidence", "stage_history"),
            pk=self.kwargs["pk"],
        )
        output_type = request.data.get("output_type", AIReviewOutput.OutputType.SUMMARY)
        valid_output_types = {choice for choice, _ in AIReviewOutput.OutputType.choices}
        if output_type not in valid_output_types:
            return Response(
                {"detail": "Invalid AI output type."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        mock_content = build_mock_ai_output(complaint)
        source_references = [
            {"type": "complaint", "id": complaint.id, "reference": complaint.reference},
            *[
                {"type": "evidence", "id": evidence.id, "file_name": evidence.original_name}
                for evidence in complaint.evidence.all()
            ],
            *[
                {"type": "stage_history", "id": history.id, "stage": history.stage}
                for history in complaint.stage_history.all()
            ],
        ]
        output = AIReviewOutput.objects.create(
            complaint=complaint,
            output_type=output_type,
            provider="mock-local",
            model_name="deterministic-placeholder",
            content={
                "integration": "mock",
                "human_review_required": True,
                "data": mock_content,
            },
            source_snapshot={
                "title": complaint.title,
                "narrative": complaint.narrative,
                "handling_lane": complaint.handling_lane,
                "status": complaint.status,
                "classification": complaint.classification,
            },
            source_references=source_references,
            generated_by=request.user,
        )
        record_audit(
            complaint,
            request.user,
            "ai_output.generated",
            output,
            {
                "provider": "mock-local",
                "output_type": output.output_type,
                "human_review_required": True,
            },
        )
        return Response(AIReviewOutputSerializer(output).data, status=status.HTTP_201_CREATED)


class AIReviewDecisionView(APIView):
    permission_classes = [IsAuthenticated, IsCaseOperationsPrivileged]

    def post(self, request, pk, output_id):
        complaint = accessible_complaint_for_user(request.user, pk)
        output = get_object_or_404(
            AIReviewOutput,
            pk=output_id,
            complaint=complaint,
        )
        if output.status != AIReviewOutput.Status.PENDING:
            return Response(
                {"detail": "This AI output has already been reviewed."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = AIReviewDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        output.status = serializer.validated_data["decision"]
        output.review_notes = serializer.validated_data.get("review_notes", "")
        output.reviewed_by = request.user
        output.reviewed_at = timezone.now()
        output.save(
            update_fields=[
                "status",
                "review_notes",
                "reviewed_by",
                "reviewed_at",
            ]
        )
        record_audit(
            complaint,
            request.user,
            "ai_output.reviewed",
            output,
            {
                "status": output.status,
                "review_notes": output.review_notes,
            },
        )
        return Response(AIReviewOutputSerializer(output).data)


class InstitutionalDashboardView(APIView):
    permission_classes = [IsAuthenticated, IsInstitutionalReportingUser]

    def get(self, request):
        complaints = Complaint.objects.all()
        status_counts = complaints.values("status").annotate(count=Count("id"))
        lane_counts = complaints.values("handling_lane").annotate(count=Count("id"))
        unassigned_count = complaints.filter(
            assigned_to__isnull=True
        ).exclude(status=Complaint.Status.CLOSED).count()
        open_count = complaints.exclude(status=Complaint.Status.CLOSED).count()
        ai_pending_count = AIReviewOutput.objects.filter(
            status=AIReviewOutput.Status.PENDING
        ).count()
        repeat_offender_count = complaints.filter(
            advocate__isnull=False
        ).values("advocate_id").annotate(count=Count("id")).filter(count__gt=1).count()

        return Response({
            "open_complaints": open_count,
            "unassigned_complaints": unassigned_count,
            "total_complaints": complaints.count(),
            "status_breakdown": list(status_counts),
            "handling_lane_breakdown": list(lane_counts),
            "pending_ai_reviews": ai_pending_count,
            "repeat_offender_indicator": {
                "count": repeat_offender_count,
                "meaning": "Advocates with more than one stored complaint; informational only.",
                "human_review_required": True,
                "does_not_establish_guilt": True,
            },
        })


class QuarterlyReportView(APIView):
    permission_classes = [IsAuthenticated, IsInstitutionalReportingUser]

    def get(self, request):
        try:
            year = int(request.query_params.get("year", timezone.now().year))
            quarter = int(request.query_params.get("quarter", ((timezone.now().month - 1) // 3) + 1))
        except (TypeError, ValueError):
            return Response(
                {"detail": "Year and quarter must be integers."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if quarter not in {1, 2, 3, 4}:
            return Response(
                {"detail": "Quarter must be from 1 to 4."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        start_month = (quarter - 1) * 3 + 1
        start = datetime(year, start_month, 1, tzinfo=timezone.get_current_timezone())
        if quarter == 4:
            end = datetime(year + 1, 1, 1, tzinfo=timezone.get_current_timezone())
        else:
            end = datetime(year, start_month + 3, 1, tzinfo=timezone.get_current_timezone())

        complaints = Complaint.objects.filter(
            created_at__gte=start,
            created_at__lt=end,
        )
        return Response({
            "period": {
                "year": year,
                "quarter": quarter,
                "start": start.isoformat(),
                "end_exclusive": end.isoformat(),
            },
            "submitted": complaints.count(),
            "closed": complaints.filter(status=Complaint.Status.CLOSED).count(),
            "status_breakdown": list(
                complaints.values("status").annotate(count=Count("id"))
            ),
            "handling_lane_breakdown": list(
                complaints.values("handling_lane").annotate(count=Count("id"))
            ),
        })


def accessible_complaint_for_user(user, complaint_id):
    complaint = get_object_or_404(Complaint.objects.select_related("advocate"), pk=complaint_id)
    if not user_can_access_complaint(user, complaint):
        from rest_framework.exceptions import NotFound
        raise NotFound()
    return complaint


class CaseAssistantConversationView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        complaint = accessible_complaint_for_user(request.user, pk)
        conversation, _ = AssistantConversation.objects.get_or_create(
            complaint=complaint,
            user=request.user,
        )
        return Response({
            "conversation_id": conversation.id,
            "messages": AssistantMessageSerializer(
                conversation.messages.all(),
                many=True,
            ).data,
            "proposed_actions": ProposedActionSerializer(
                conversation.proposed_actions.select_related("reviewed_by").all(),
                many=True,
            ).data,
        })

    @transaction.atomic
    def post(self, request, pk):
        complaint = accessible_complaint_for_user(request.user, pk)
        question = request.data.get("message", "")
        if not isinstance(question, str) or not question.strip():
            return Response(
                {"message": "A message is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if len(question) > 4000:
            return Response(
                {"message": "Messages must not exceed 4,000 characters."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        conversation, _ = AssistantConversation.objects.get_or_create(
            complaint=complaint,
            user=request.user,
        )
        user_message = AssistantMessage.objects.create(
            conversation=conversation,
            sender=AssistantMessage.Sender.USER,
            body=question.strip(),
        )
        context = answer_case_question(complaint, question)
        assistant_message = AssistantMessage.objects.create(
            conversation=conversation,
            sender=AssistantMessage.Sender.ASSISTANT,
            body=context["body"],
            content=context["content"],
            source_references=context["source_references"],
        )
        actions = [
            ProposedAction.objects.create(
                conversation=conversation,
                message=assistant_message,
                kind=action["kind"],
                title=action["title"],
                payload=action["payload"],
                source_references=action["source_references"],
            )
            for action in context["suggested_actions"]
        ]
        record_audit(
            complaint,
            request.user,
            "assistant.conversation_message",
            assistant_message,
            {
                "user_message_id": user_message.id,
                "assistant_message_id": assistant_message.id,
                "proposed_action_ids": [action.id for action in actions],
                "provider": "mock-local",
            },
        )
        return Response(
            {
                "user_message": AssistantMessageSerializer(user_message).data,
                "assistant_message": AssistantMessageSerializer(assistant_message).data,
                "proposed_actions": ProposedActionSerializer(actions, many=True).data,
                "provider": "mock-local",
            },
            status=status.HTTP_201_CREATED,
        )


class ProposedActionReviewView(APIView):
    permission_classes = [IsAuthenticated, IsCaseOperationsPrivileged]

    @transaction.atomic
    def post(self, request, pk, action_id):
        complaint = accessible_complaint_for_user(request.user, pk)
        action = get_object_or_404(
            ProposedAction.objects.select_related("conversation"),
            pk=action_id,
            conversation__complaint=complaint,
        )
        serializer = ProposedActionReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        decision = serializer.validated_data["decision"]
        if action.status in {
            ProposedAction.Status.ACCEPTED,
            ProposedAction.Status.REJECTED,
        }:
            return Response(
                {"detail": "This proposal has already been accepted or rejected."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if decision == "edit":
            action.payload = serializer.validated_data["payload"]
            action.status = ProposedAction.Status.EDITED
            action.review_notes = serializer.validated_data.get("review_notes", "")
            action.reviewed_by = request.user
            action.reviewed_at = timezone.now()
        elif decision == "reject":
            action.status = ProposedAction.Status.REJECTED
            action.review_notes = serializer.validated_data.get("review_notes", "")
            action.reviewed_by = request.user
            action.reviewed_at = timezone.now()
        else:
            if action.status not in {
                ProposedAction.Status.PENDING,
                ProposedAction.Status.EDITED,
            }:
                return Response(
                    {"detail": "Only pending or edited proposals may be accepted."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            action.status = ProposedAction.Status.ACCEPTED
            action.review_notes = serializer.validated_data.get("review_notes", "")
            action.reviewed_by = request.user
            action.reviewed_at = timezone.now()
            if action.kind == ProposedAction.Kind.TASK:
                task_serializer = CaseTaskSerializer(data=action.payload)
                task_serializer.is_valid(raise_exception=True)
                task = task_serializer.save(
                    complaint=complaint,
                    owner=request.user,
                    created_by=request.user,
                    source_action=action,
                )
                record_audit(
                    complaint,
                    request.user,
                    "task.created_from_assistant_proposal",
                    task,
                    {"source_action": action.id},
                )
        action.save()
        record_audit(
            complaint,
            request.user,
            f"assistant.proposal_{decision}",
            action,
            {
                "status": action.status,
                "payload": action.payload,
                "review_notes": action.review_notes,
            },
        )
        return Response(ProposedActionSerializer(action).data)


class CaseTaskListView(generics.ListAPIView):
    serializer_class = CaseTaskSerializer
    permission_classes = [IsAuthenticated, IsCaseOperationsPrivileged]

    def get_queryset(self):
        queryset = CaseTask.objects.select_related(
            "complaint",
            "owner",
            "created_by",
            "source_action",
        )
        complaint_id = self.request.query_params.get("complaint")
        if complaint_id:
            queryset = queryset.filter(complaint_id=complaint_id)
        if self.request.user.role == User.Role.ACC_OFFICER:
            queryset = queryset.filter(owner=self.request.user)
        elif self.request.user.role in CASE_TEAM_ROLES:
            queryset = queryset.filter(owner=self.request.user)
        return queryset


class CaseTaskUpdateView(generics.RetrieveUpdateAPIView):
    serializer_class = CaseTaskSerializer
    permission_classes = [IsAuthenticated, IsCaseOperationsPrivileged]
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        queryset = CaseTask.objects.select_related(
            "complaint",
            "owner",
            "created_by",
            "source_action",
        )
        if self.request.user.role in CASE_TEAM_ROLES | {User.Role.ACC_OFFICER}:
            queryset = queryset.filter(owner=self.request.user)
        return queryset
