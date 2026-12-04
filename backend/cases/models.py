from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils import timezone


class ComplainantProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="complainant_profile",
    )
    phone = models.CharField(max_length=32, blank=True)
    identity_number = models.CharField(max_length=64, blank=True)
    address = models.TextField(blank=True)

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} — Complainant"


class AdvocateProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="advocate_profile",
    )
    advocate_number = models.CharField(max_length=64, unique=True)
    firm_name = models.CharField(max_length=255, blank=True)
    phone = models.CharField(max_length=32, blank=True)
    address = models.TextField(blank=True)

    def __str__(self):
        return f"{self.advocate_number} — {self.user.get_full_name() or self.user.username}"


class Complaint(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        SCREENED = "screened", "Screened"
        ASSIGNED = "assigned", "Assigned"
        INVESTIGATION = "investigation", "Investigation"
        RECONCILIATION = "reconciliation", "Reconciliation"
        DECISION = "decision", "Decision"
        CLOSED = "closed", "Closed"

    class HandlingLane(models.TextChoices):
        REDIRECT_REJECT = "redirect_reject", "Redirect / Reject"
        QUICK_RECONCILIATION = "quick_reconciliation", "Quick Reconciliation"
        MONEY_RECOVERY = "money_recovery", "Money Recovery"
        SERIOUS_MISCONDUCT = "serious_misconduct", "Serious Misconduct"
        NON_RESPONSIVE_RESPONDENT = "non_responsive", "Non-responsive Respondent"
        POST_DECISION = "post_decision", "Post-decision"

    reference = models.CharField(max_length=32, unique=True, editable=False)
    complainant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="submitted_complaints",
    )
    advocate = models.ForeignKey(
        AdvocateProfile,
        on_delete=models.PROTECT,
        related_name="complaints",
        null=True,
        blank=True,
    )
    title = models.CharField(max_length=255)
    narrative = models.TextField()
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.SUBMITTED,
    )
    handling_lane = models.CharField(
        max_length=32,
        choices=HandlingLane.choices,
        blank=True,
    )
    classification = models.TextField(blank=True)
    screened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="screened_complaints",
        null=True,
        blank=True,
    )
    screened_at = models.DateTimeField(null=True, blank=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="assigned_complaints",
        null=True,
        blank=True,
    )
    assigned_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.reference:
            year = timezone.now().year
            prefix = f"ACC-{year}-"
            latest = (
                Complaint.objects.filter(reference__startswith=prefix)
                .order_by("-reference")
                .values_list("reference", flat=True)
                .first()
            )
            next_number = 1
            if latest:
                try:
                    next_number = int(latest.rsplit("-", 1)[-1]) + 1
                except (TypeError, ValueError):
                    next_number = 1
            self.reference = f"{prefix}{next_number:05d}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.reference} — {self.title}"


class ComplaintStageHistory(models.Model):
    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name="stage_history",
    )
    stage = models.CharField(max_length=50)
    status = models.CharField(max_length=20)
    action = models.CharField(max_length=255)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="case_actions",
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class CaseAssignment(models.Model):
    class AssignmentRole(models.TextChoices):
        INTAKE = "intake", "Intake"
        INVESTIGATION = "investigation", "Investigation"
        RECONCILIATION = "reconciliation", "Reconciliation"
        LEGAL_REVIEW = "legal_review", "Legal review"
        COMMISSIONER_REVIEW = "commissioner_review", "Commissioner review"

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name="case_assignments",
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="case_assignments",
    )
    assignment_role = models.CharField(max_length=32, choices=AssignmentRole.choices)
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_case_assignments",
    )
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)
    assigned_at = models.DateTimeField(auto_now_add=True)
    ended_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="ended_case_assignments",
        null=True,
        blank=True,
    )
    ended_at = models.DateTimeField(null=True, blank=True)
    end_reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-assigned_at"]
        constraints = [
            models.UniqueConstraint(
                fields=("complaint", "assignee", "assignment_role"),
                condition=models.Q(is_active=True),
                name="unique_active_case_assignment",
            )
        ]


def evidence_upload_path(instance, filename):
    return f"complaints/{instance.complaint.reference}/{filename}"


def validate_evidence_file(file):
    if file.size > 10 * 1024 * 1024:
        raise ValidationError("Evidence files must not exceed 10 MB.")


class Evidence(models.Model):
    class Category(models.TextChoices):
        COMPLAINT = "complaint", "Complaint"
        ADVOCATE_RESPONSE = "advocate_response", "Advocate response"
        SUPPORTING_EVIDENCE = "supporting_evidence", "Supporting evidence"
        CORRESPONDENCE = "correspondence", "Correspondence"
        PAYMENT_RECORD = "payment_record", "Payment record"
        AGREEMENT = "agreement", "Agreement"
        INVESTIGATION_REPORT = "investigation_report", "Investigation report"
        DECISION = "decision", "Decision or order"
        OTHER = "other", "Other"

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name="evidence",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_evidence",
    )
    category = models.CharField(
        max_length=32,
        choices=Category.choices,
        default=Category.SUPPORTING_EVIDENCE,
    )
    file = models.FileField(
        upload_to=evidence_upload_path,
        validators=[
            FileExtensionValidator(
                allowed_extensions=["pdf", "jpg", "jpeg", "png", "doc", "docx"]
            ),
            validate_evidence_file,
        ],
    )
    description = models.CharField(max_length=255, blank=True)
    original_name = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.complaint.reference} — {self.original_name}"


class AuditLog(models.Model):
    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.PROTECT,
        related_name="audit_logs",
        null=True,
        blank=True,
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="case_audit_logs",
    )
    action = models.CharField(max_length=100)
    object_type = models.CharField(max_length=100)
    object_id = models.CharField(max_length=64)
    changes = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.created_at.isoformat()} {self.actor.username} {self.action}"


def record_audit(complaint, actor, action, obj, changes=None):
    return AuditLog.objects.create(
        complaint=complaint,
        actor=actor,
        action=action,
        object_type=obj.__class__.__name__,
        object_id=str(obj.pk),
        changes=changes or {},
    )


class Investigation(models.Model):
    complaint = models.OneToOneField(
        Complaint,
        on_delete=models.CASCADE,
        related_name="investigation",
    )
    assigned_officer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="investigations",
    )
    summary = models.TextField(blank=True)
    findings = models.TextField(blank=True)
    is_closed = models.BooleanField(default=False)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="closed_investigations",
        null=True,
        blank=True,
    )
    closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Investigation — {self.complaint.reference}"


class Notice(models.Model):
    class NoticeType(models.TextChoices):
        INFORMATION = "information", "Information"
        RESPONSE_REQUEST = "response_request", "Response request"
        HEARING = "hearing", "Hearing"
        REMINDER = "reminder", "Reminder"

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name="notices",
    )
    notice_type = models.CharField(max_length=20, choices=NoticeType.choices)
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="received_notices",
    )
    subject = models.CharField(max_length=255)
    message = models.TextField()
    due_at = models.DateTimeField(null=True, blank=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="issued_notices",
    )
    issued_at = models.DateTimeField(auto_now_add=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-issued_at"]


class ReconciliationOffer(models.Model):
    class Status(models.TextChoices):
        OFFERED = "offered", "Offered"
        COUNTERED = "countered", "Countered"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name="reconciliation_offers",
    )
    offered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reconciliation_offers",
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    terms = models.TextField()
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OFFERED,
    )
    parent_offer = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="counteroffers",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class Settlement(models.Model):
    class Status(models.TextChoices):
        AGREED = "agreed", "Agreed"
        PAYMENT_PENDING = "payment_pending", "Payment pending"
        PAYMENT_REPORTED = "payment_reported", "Payment reported"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    complaint = models.OneToOneField(
        Complaint,
        on_delete=models.CASCADE,
        related_name="settlement",
    )
    offer = models.OneToOneField(
        ReconciliationOffer,
        on_delete=models.PROTECT,
        related_name="settlement",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.AGREED,
    )
    agreed_amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_reference = models.CharField(max_length=255, blank=True)
    payment_confirmed_at = models.DateTimeField(null=True, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_settlements",
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class CommissionerDecision(models.Model):
    class DecisionType(models.TextChoices):
        DISMISS = "dismiss", "Dismiss"
        DIRECT_SETTLEMENT = "direct_settlement", "Direct settlement"
        ORDER_COMPLIANCE = "order_compliance", "Order compliance"
        REFER = "refer", "Refer"
        OTHER = "other", "Other"

    complaint = models.OneToOneField(
        Complaint,
        on_delete=models.CASCADE,
        related_name="decision",
    )
    commissioner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="commissioner_decisions",
    )
    decision_type = models.CharField(max_length=20, choices=DecisionType.choices)
    reasons = models.TextField()
    effective_at = models.DateTimeField(null=True, blank=True)
    is_final = models.BooleanField(default=False)
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def clean(self):
        if not self.reasons.strip():
            raise ValidationError({"reasons": "Decision reasons are required."})


class Appeal(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under review"
        UPHELD = "upheld", "Upheld"
        OVERTURNED = "overturned", "Overturned"
        DISMISSED = "dismissed", "Dismissed"

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name="appeals",
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="submitted_appeals",
    )
    grounds = models.TextField()
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.SUBMITTED,
    )
    outcome_notes = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reviewed_appeals",
        null=True,
        blank=True,
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Referral(models.Model):
    class Status(models.TextChoices):
        CREATED = "created", "Created"
        SENT = "sent", "Sent"
        ACKNOWLEDGED = "acknowledged", "Acknowledged"
        CLOSED = "closed", "Closed"

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name="referrals",
    )
    destination = models.CharField(max_length=255)
    reason = models.TextField()
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.CREATED,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_referrals",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class ComplianceRecord(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        IN_PROGRESS = "in_progress", "In progress"
        COMPLIANT = "compliant", "Compliant"
        NON_COMPLIANT = "non_compliant", "Non-compliant"

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name="compliance_records",
    )
    requirement = models.TextField()
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    due_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="compliance_records",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class AIReviewOutput(models.Model):
    class OutputType(models.TextChoices):
        SUMMARY = "summary", "Summary"
        CLASSIFICATION = "classification", "Classification"
        TIMELINE = "timeline", "Timeline"
        BACKLOG = "backlog", "Backlog"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending human review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name="ai_outputs",
        null=True,
        blank=True,
    )
    output_type = models.CharField(max_length=20, choices=OutputType.choices)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    provider = models.CharField(
        max_length=100,
        default="mock-local",
        help_text="Integration provider name; mock-local is not a real AI service.",
    )
    model_name = models.CharField(
        max_length=100,
        blank=True,
        help_text="Optional provider model identifier.",
    )
    content = models.JSONField(default=dict)
    source_snapshot = models.JSONField(
        default=dict,
        help_text="Traceable input fields and evidence references used to generate the output.",
    )
    source_references = models.JSONField(
        default=list,
        help_text="References to complaint fields, evidence records, or case history.",
    )
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="generated_ai_outputs",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reviewed_ai_outputs",
        null=True,
        blank=True,
    )
    review_notes = models.TextField(blank=True)
    generated_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-generated_at"]

    def __str__(self):
        return f"{self.get_output_type_display()} — {self.status}"


class AssistantConversation(models.Model):
    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name="assistant_conversations",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="assistant_conversations",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=("complaint", "user"),
                name="unique_case_assistant_conversation_per_user",
            )
        ]


class AssistantMessage(models.Model):
    class Sender(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"

    conversation = models.ForeignKey(
        AssistantConversation,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    sender = models.CharField(max_length=16, choices=Sender.choices)
    body = models.TextField()
    content = models.JSONField(default=dict, blank=True)
    source_references = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class ProposedAction(models.Model):
    class Kind(models.TextChoices):
        TASK = "task", "Create task"
        DOCUMENT_CHECKLIST = "document_checklist", "Document checklist"
        NOTICE_DRAFT = "notice_draft", "Notice draft"
        CASE_SUMMARY = "case_summary", "Case summary"
        INVESTIGATION_CHECKLIST = "investigation_checklist", "Investigation checklist"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        ACCEPTED = "accepted", "Accepted"
        EDITED = "edited", "Edited"
        REJECTED = "rejected", "Rejected"

    conversation = models.ForeignKey(
        AssistantConversation,
        on_delete=models.CASCADE,
        related_name="proposed_actions",
    )
    message = models.ForeignKey(
        AssistantMessage,
        on_delete=models.CASCADE,
        related_name="proposed_actions",
    )
    kind = models.CharField(max_length=32, choices=Kind.choices)
    title = models.CharField(max_length=255)
    payload = models.JSONField(default=dict)
    source_references = models.JSONField(default=list, blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reviewed_proposed_actions",
        null=True,
        blank=True,
    )
    review_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]


class CaseTask(models.Model):
    class Status(models.TextChoices):
        TODO = "todo", "To do"
        IN_PROGRESS = "in_progress", "In progress"
        DONE = "done", "Done"
        CANCELLED = "cancelled", "Cancelled"

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name="tasks",
    )
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="case_tasks",
    )
    due_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.TODO,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_case_tasks",
    )
    source_action = models.ForeignKey(
        ProposedAction,
        on_delete=models.SET_NULL,
        related_name="created_tasks",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["due_at", "created_at"]
