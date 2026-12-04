from django.contrib import admin

from .models import (
    AIReviewOutput,
    AdvocateProfile,
    Appeal,
    AuditLog,
    CaseAssignment,
    CommissionerDecision,
    ComplianceRecord,
    ComplainantProfile,
    Complaint,
    ComplaintStageHistory,
    Evidence,
    Investigation,
    Notice,
    ReconciliationOffer,
    Referral,
    Settlement,
)


@admin.register(ComplainantProfile)
class ComplainantProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "phone")
    search_fields = ("user__username", "user__email", "phone", "identity_number")


@admin.register(AdvocateProfile)
class AdvocateProfileAdmin(admin.ModelAdmin):
    list_display = ("advocate_number", "user", "firm_name")
    search_fields = ("advocate_number", "firm_name", "user__username", "user__email")


class StageHistoryInline(admin.TabularInline):
    model = ComplaintStageHistory
    extra = 0
    readonly_fields = ("stage", "status", "action", "actor", "notes", "created_at")


class EvidenceInline(admin.TabularInline):
    model = Evidence
    extra = 0
    readonly_fields = ("uploaded_by", "file", "description", "original_name", "created_at")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor", "action", "object_type", "object_id")
    list_filter = ("action", "object_type")
    readonly_fields = (
        "complaint",
        "actor",
        "action",
        "object_type",
        "object_id",
        "changes",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(Investigation)
admin.site.register(Notice)
admin.site.register(ReconciliationOffer)
admin.site.register(Settlement)
admin.site.register(CommissionerDecision)
admin.site.register(Appeal)
admin.site.register(Referral)
admin.site.register(ComplianceRecord)
admin.site.register(AIReviewOutput)


@admin.register(CaseAssignment)
class CaseAssignmentAdmin(admin.ModelAdmin):
    list_display = (
        "complaint",
        "assignee",
        "assignment_role",
        "assigned_by",
        "is_active",
        "assigned_at",
        "ended_at",
    )
    list_filter = ("assignment_role", "is_active")
    search_fields = ("complaint__reference", "assignee__username")
    readonly_fields = (
        "complaint",
        "assignee",
        "assignment_role",
        "assigned_by",
        "is_active",
        "notes",
        "assigned_at",
        "ended_by",
        "ended_at",
        "end_reason",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = ("reference", "title", "complainant", "status", "handling_lane", "assigned_to")
    list_filter = ("status", "handling_lane")
    search_fields = ("reference", "title", "narrative", "complainant__username")
    readonly_fields = ("reference", "created_at", "updated_at")
    inlines = [StageHistoryInline, EvidenceInline]
