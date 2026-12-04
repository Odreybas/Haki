from django.core.files.uploadedfile import SimpleUploadedFile
from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from .models import (
    AIReviewOutput,
    AssistantConversation,
    CaseAssignment,
    CaseTask,
    AdvocateProfile,
    CommissionerDecision,
    Complaint,
    Notice,
    ProposedAction,
    Settlement,
)

User = get_user_model()


class ComplaintApiTests(APITestCase):
    def setUp(self):
        self.complainant = User.objects.create_user(
            username="complainant",
            email="complainant@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.COMPLAINANT,
        )
        self.other_complainant = User.objects.create_user(
            username="other",
            email="other@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.COMPLAINANT,
        )
        self.officer = User.objects.create_user(
            username="officer",
            email="officer@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.ACC_OFFICER,
        )
        self.advocate_user = User.objects.create_user(
            username="advocate",
            email="advocate@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.ADVOCATE,
        )
        self.advocate = AdvocateProfile.objects.create(
            user=self.advocate_user,
            advocate_number="ADV-100",
            firm_name="Test Chambers",
        )

    def test_complainant_can_submit_and_track_own_complaint(self):
        self.client.force_authenticate(self.complainant)
        response = self.client.post(
            "/api/complaints/",
            {
                "title": "Fees not accounted for",
                "narrative": "The advocate did not provide an account of retained funds.",
                "advocate_number": "ADV-100",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertRegex(response.data["reference"], r"^ACC-\d{4}-\d{5}$")

        complaint = Complaint.objects.get(reference=response.data["reference"])
        self.assertEqual(complaint.complainant, self.complainant)
        self.assertEqual(complaint.advocate, self.advocate)
        self.assertEqual(complaint.status, Complaint.Status.SUBMITTED)
        self.assertEqual(complaint.stage_history.count(), 1)

        detail = self.client.get(f"/api/complaints/{complaint.id}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["reference"], complaint.reference)

        self.client.force_authenticate(self.other_complainant)
        denied = self.client.get(f"/api/complaints/{complaint.id}/")
        self.assertEqual(denied.status_code, 404)

    def test_officer_can_screen_and_assign_complaint(self):
        complaint = Complaint.objects.create(
            complainant=self.complainant,
            advocate=self.advocate,
            title="Complaint",
            narrative="A description of the complaint.",
        )

        self.client.force_authenticate(self.officer)
        screened = self.client.post(
            f"/api/complaints/{complaint.id}/screen/",
            {
                "handling_lane": Complaint.HandlingLane.MONEY_RECOVERY,
                "classification": "Money recovery screening classification",
                "notes": "Initial screening complete.",
            },
            format="json",
        )
        self.assertEqual(screened.status_code, 200)
        complaint.refresh_from_db()
        self.assertEqual(complaint.status, Complaint.Status.SCREENED)
        self.assertEqual(complaint.handling_lane, Complaint.HandlingLane.MONEY_RECOVERY)
        self.assertEqual(complaint.screened_by, self.officer)

        assigned = self.client.post(
            f"/api/complaints/{complaint.id}/assign/",
            {"assigned_to": self.officer.id, "notes": "Assigned for investigation."},
            format="json",
        )
        self.assertEqual(assigned.status_code, 200)
        complaint.refresh_from_db()
        self.assertEqual(complaint.status, Complaint.Status.ASSIGNED)
        self.assertEqual(complaint.assigned_to, self.officer)
        self.assertEqual(complaint.stage_history.count(), 2)

    def test_complainant_cannot_screen_or_assign_complaint(self):
        complaint = Complaint.objects.create(
            complainant=self.complainant,
            title="Complaint",
            narrative="A description of the complaint.",
        )
        self.client.force_authenticate(self.complainant)

        screen = self.client.post(
            f"/api/complaints/{complaint.id}/screen/",
            {"handling_lane": Complaint.HandlingLane.QUICK_RECONCILIATION},
            format="json",
        )
        assign = self.client.post(
            f"/api/complaints/{complaint.id}/assign/",
            {"assigned_to": self.officer.id},
            format="json",
        )

        self.assertEqual(screen.status_code, 403)
        self.assertEqual(assign.status_code, 403)

    def test_complainant_can_upload_evidence_to_owned_complaint(self):
        complaint = Complaint.objects.create(
            complainant=self.complainant,
            title="Complaint",
            narrative="A description of the complaint.",
        )
        evidence_file = SimpleUploadedFile(
            "receipt.pdf",
            b"%PDF-1.4 test evidence",
            content_type="application/pdf",
        )
        self.client.force_authenticate(self.complainant)

        response = self.client.post(
            f"/api/complaints/{complaint.id}/evidence/",
            {"file": evidence_file, "description": "Payment receipt"},
            format="multipart",
        )

        self.assertEqual(response.status_code, 201)
        evidence = complaint.evidence.get()
        self.assertEqual(evidence.original_name, "receipt.pdf")
        self.assertEqual(evidence.uploaded_by, self.complainant)

    def test_advocate_only_sees_cases_linked_to_advocate_record(self):
        linked = Complaint.objects.create(
            complainant=self.complainant,
            advocate=self.advocate,
            title="Linked complaint",
            narrative="Linked to this advocate.",
        )
        Complaint.objects.create(
            complainant=self.complainant,
            title="Unlinked complaint",
            narrative="No advocate linked.",
        )
        self.client.force_authenticate(self.advocate_user)

        response = self.client.get("/api/complaints/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["reference"], linked.reference)


class CaseOperationsApiTests(APITestCase):
    def setUp(self):
        self.complainant = User.objects.create_user(
            username="operations-complainant",
            email="operations-complainant@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.COMPLAINANT,
        )
        self.officer = User.objects.create_user(
            username="operations-officer",
            email="operations-officer@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.ACC_OFFICER,
        )
        self.commissioner = User.objects.create_user(
            username="commissioner",
            email="commissioner@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.COMMISSIONER,
        )
        self.advocate_user = User.objects.create_user(
            username="operations-advocate",
            email="operations-advocate@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.ADVOCATE,
        )
        self.advocate = AdvocateProfile.objects.create(
            user=self.advocate_user,
            advocate_number="ADV-200",
        )
        self.complaint = Complaint.objects.create(
            complainant=self.complainant,
            advocate=self.advocate,
            title="Operations complaint",
            narrative="Operations test narrative.",
        )

    def test_officer_can_update_investigation_and_create_audit_log(self):
        self.complaint.assigned_to = self.officer
        self.complaint.save(update_fields=["assigned_to"])
        self.client.force_authenticate(self.officer)

        response = self.client.patch(
            f"/api/complaints/{self.complaint.id}/investigation/",
            {
                "summary": "Evidence has been reviewed.",
                "findings": "Further verification is required.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["summary"], "Evidence has been reviewed.")
        self.complaint.refresh_from_db()
        self.assertEqual(self.complaint.status, Complaint.Status.INVESTIGATION)
        self.assertTrue(self.complaint.audit_logs.filter(action="investigation.updated").exists())

    def test_officer_can_issue_notice_and_recipient_can_acknowledge_it(self):
        self.client.force_authenticate(self.officer)
        issued = self.client.post(
            f"/api/complaints/{self.complaint.id}/notices/",
            {
                "notice_type": Notice.NoticeType.RESPONSE_REQUEST,
                "recipient": self.advocate_user.id,
                "subject": "Response requested",
                "message": "Please provide a written response.",
            },
            format="json",
        )
        self.assertEqual(issued.status_code, 201)

        self.client.force_authenticate(self.advocate_user)
        acknowledged = self.client.post(
            f"/api/notices/{issued.data['id']}/acknowledge/",
            {},
            format="json",
        )
        self.assertEqual(acknowledged.status_code, 200)
        self.assertIsNotNone(acknowledged.data["acknowledged_at"])

    def test_accepted_offer_can_create_settlement_and_close_when_completed(self):
        from .models import ReconciliationOffer

        offer = ReconciliationOffer.objects.create(
            complaint=self.complaint,
            offered_by=self.advocate_user,
            amount="10000.00",
            terms="Payment terms",
            status=ReconciliationOffer.Status.ACCEPTED,
        )
        self.client.force_authenticate(self.officer)

        created = self.client.post(
            f"/api/complaints/{self.complaint.id}/settlement/",
            {
                "offer": offer.id,
                "status": Settlement.Status.PAYMENT_PENDING,
                "agreed_amount": "10000.00",
                "notes": "Settlement recorded.",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201)

        completed = self.client.patch(
            f"/api/complaints/{self.complaint.id}/settlement/",
            {"status": Settlement.Status.COMPLETED},
            format="json",
        )
        self.assertEqual(completed.status_code, 200)
        self.complaint.refresh_from_db()
        self.assertEqual(self.complaint.status, Complaint.Status.CLOSED)
        self.assertTrue(self.complaint.settlement.payment_confirmed_at)

    def test_commissioner_decision_is_reviewable_and_audited(self):
        self.client.force_authenticate(self.commissioner)
        response = self.client.post(
            f"/api/complaints/{self.complaint.id}/decision/",
            {
                "decision_type": CommissionerDecision.DecisionType.OTHER,
                "reasons": "The officer's report and evidence were reviewed.",
                "is_final": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["commissioner_name"], "commissioner")
        self.assertIsNotNone(response.data["approved_at"])
        self.complaint.refresh_from_db()
        self.assertEqual(self.complaint.status, Complaint.Status.DECISION)
        self.assertTrue(self.complaint.audit_logs.filter(action="commissioner.decision_approved").exists())

    def test_only_privileged_roles_can_read_audit_log(self):
        self.client.force_authenticate(self.complainant)
        denied = self.client.get(f"/api/complaints/{self.complaint.id}/audit-log/")
        self.assertEqual(denied.status_code, 200)
        self.assertEqual(list(denied.data), [])

        self.client.force_authenticate(self.officer)
        allowed = self.client.get(f"/api/complaints/{self.complaint.id}/audit-log/")
        self.assertEqual(allowed.status_code, 200)


class InstitutionalIntelligenceApiTests(APITestCase):
    def setUp(self):
        self.complainant = User.objects.create_user(
            username="intelligence-complainant",
            email="intelligence-complainant@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.COMPLAINANT,
        )
        self.officer = User.objects.create_user(
            username="intelligence-officer",
            email="intelligence-officer@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.ACC_OFFICER,
        )
        self.secretary = User.objects.create_user(
            username="secretary",
            email="secretary@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.SECRETARY,
        )
        self.complaint = Complaint.objects.create(
            complainant=self.complainant,
            title="Intelligence complaint",
            narrative="The complaint narrative provides the mock AI source material.",
        )

    def test_mock_ai_output_requires_human_review_and_is_traceable(self):
        self.client.force_authenticate(self.officer)
        response = self.client.post(
            f"/api/complaints/{self.complaint.id}/ai-outputs/",
            {"output_type": AIReviewOutput.OutputType.SUMMARY},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["provider"], "mock-local")
        self.assertEqual(response.data["status"], AIReviewOutput.Status.PENDING)
        self.assertTrue(response.data["content"]["human_review_required"])
        self.assertTrue(response.data["source_references"])
        self.assertTrue(
            self.complaint.audit_logs.filter(action="ai_output.generated").exists()
        )

        review = self.client.post(
            f"/api/complaints/{self.complaint.id}/ai-outputs/{response.data['id']}/review/",
            {"decision": AIReviewOutput.Status.APPROVED, "review_notes": "Reviewed by officer."},
            format="json",
        )
        self.assertEqual(review.status_code, 200)
        self.assertEqual(review.data["status"], AIReviewOutput.Status.APPROVED)
        self.assertIsNotNone(review.data["reviewed_at"])
        self.complaint.refresh_from_db()
        self.assertEqual(self.complaint.status, Complaint.Status.SUBMITTED)

    def test_complainant_cannot_generate_or_review_ai_output(self):
        self.client.force_authenticate(self.complainant)
        generated = self.client.post(
            f"/api/complaints/{self.complaint.id}/ai-outputs/",
            {"output_type": AIReviewOutput.OutputType.CLASSIFICATION},
            format="json",
        )
        self.assertEqual(generated.status_code, 403)

    def test_institutional_dashboard_and_quarterly_report_are_privileged(self):
        self.client.force_authenticate(self.complainant)
        denied_dashboard = self.client.get("/api/institutional/dashboard/")
        denied_report = self.client.get("/api/institutional/reports/quarterly/?year=2026&quarter=4")
        self.assertEqual(denied_dashboard.status_code, 403)
        self.assertEqual(denied_report.status_code, 403)

        self.client.force_authenticate(self.secretary)
        dashboard = self.client.get("/api/institutional/dashboard/")
        report = self.client.get("/api/institutional/reports/quarterly/?year=2026&quarter=4")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn("repeat_offender_indicator", dashboard.data)
        self.assertTrue(dashboard.data["repeat_offender_indicator"]["human_review_required"])
        self.assertTrue(dashboard.data["repeat_offender_indicator"]["does_not_establish_guilt"])
        self.assertEqual(report.status_code, 200)
        self.assertEqual(report.data["period"]["quarter"], 4)

    def test_rejection_requires_review_notes(self):
        self.client.force_authenticate(self.officer)
        generated = self.client.post(
            f"/api/complaints/{self.complaint.id}/ai-outputs/",
            {"output_type": AIReviewOutput.OutputType.TIMELINE},
            format="json",
        )
        rejected = self.client.post(
            f"/api/complaints/{self.complaint.id}/ai-outputs/{generated.data['id']}/review/",
            {"decision": AIReviewOutput.Status.REJECTED},
            format="json",
        )
        self.assertEqual(rejected.status_code, 400)
        self.assertIn("review_notes", rejected.data)


class CaseWorkspaceAssistantApiTests(APITestCase):
    def setUp(self):
        self.complainant = User.objects.create_user(
            username="workspace-complainant",
            email="workspace-complainant@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.COMPLAINANT,
        )
        self.officer = User.objects.create_user(
            username="workspace-officer",
            email="workspace-officer@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.ACC_OFFICER,
        )
        self.outsider = User.objects.create_user(
            username="workspace-outsider",
            email="workspace-outsider@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.COMPLAINANT,
        )
        self.complaint = Complaint.objects.create(
            complainant=self.complainant,
            title="Unaccounted client funds",
            narrative="The complainant says retained client funds have not been accounted for.",
        )

    def test_assistant_uses_case_context_sources_and_proposes_reviewable_work(self):
        self.client.force_authenticate(self.officer)
        response = self.client.post(
            f"/api/complaints/{self.complaint.id}/assistant/",
            {"message": "What information and documents are missing before we proceed?"},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["provider"], "mock-local")
        assistant_message = response.data["assistant_message"]
        self.assertTrue(assistant_message["source_references"])
        self.assertIn("Missing documents", assistant_message["body"])
        self.assertEqual(len(response.data["proposed_actions"]), 2)
        self.assertTrue(
            all(
                action["status"] == ProposedAction.Status.PENDING
                for action in response.data["proposed_actions"]
            )
        )
        self.assertEqual(
            AssistantConversation.objects.filter(
                complaint=self.complaint,
                user=self.officer,
            ).count(),
            1,
        )
        conversation = AssistantConversation.objects.get(
            complaint=self.complaint,
            user=self.officer,
        )
        self.assertEqual(conversation.messages.count(), 2)

    def test_assistant_conversation_is_scoped_to_case_access(self):
        self.client.force_authenticate(self.outsider)
        response = self.client.get(f"/api/complaints/{self.complaint.id}/assistant/")
        self.assertEqual(response.status_code, 404)

    def test_staff_may_edit_then_accept_suggested_task_without_invented_deadline(self):
        self.client.force_authenticate(self.officer)
        response = self.client.post(
            f"/api/complaints/{self.complaint.id}/assistant/",
            {"message": "Identify missing information and suggest next steps."},
            format="json",
        )
        task_action = next(
            item
            for item in response.data["proposed_actions"]
            if item["kind"] == ProposedAction.Kind.TASK
        )
        action_url = (
            f"/api/complaints/{self.complaint.id}/assistant/actions/"
            f"{task_action['id']}/review/"
        )

        edited = self.client.post(
            action_url,
            {
                "decision": "edit",
                "payload": {
                    "title": "Officer review of missing information",
                    "description": "Review the proposed document gaps.",
                    "due_at": None,
                },
                "review_notes": "Adjusted wording.",
            },
            format="json",
        )
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.data["status"], ProposedAction.Status.EDITED)
        self.assertEqual(edited.data["reviewed_by_name"], self.officer.username)
        self.assertEqual(CaseTask.objects.count(), 0)

        accepted = self.client.post(
            action_url,
            {"decision": "accept"},
            format="json",
        )
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(accepted.data["status"], ProposedAction.Status.ACCEPTED)
        task = CaseTask.objects.get()
        self.assertEqual(task.title, "Officer review of missing information")
        self.assertEqual(task.owner, self.officer)
        self.assertIsNone(task.due_at)
        self.assertEqual(task.source_action_id, task_action["id"])
        self.assertTrue(
            self.complaint.audit_logs.filter(
                action="task.created_from_assistant_proposal"
            ).exists()
        )

    def test_terminal_proposal_cannot_be_reopened_or_create_duplicate_tasks(self):
        self.client.force_authenticate(self.officer)
        response = self.client.post(
            f"/api/complaints/{self.complaint.id}/assistant/",
            {"message": "Identify missing information."},
            format="json",
        )
        task_action = next(
            item
            for item in response.data["proposed_actions"]
            if item["kind"] == ProposedAction.Kind.TASK
        )
        action_url = (
            f"/api/complaints/{self.complaint.id}/assistant/actions/"
            f"{task_action['id']}/review/"
        )

        accepted = self.client.post(
            action_url,
            {"decision": "accept"},
            format="json",
        )
        self.assertEqual(accepted.status_code, 200)

        edit_after_accept = self.client.post(
            action_url,
            {
                "decision": "edit",
                "payload": {"title": "Changed after acceptance"},
            },
            format="json",
        )
        accept_again = self.client.post(
            action_url,
            {"decision": "accept"},
            format="json",
        )

        self.assertEqual(edit_after_accept.status_code, 400)
        self.assertEqual(accept_again.status_code, 400)
        self.assertEqual(CaseTask.objects.count(), 1)

    def test_rejected_proposal_cannot_be_accepted_later(self):
        self.client.force_authenticate(self.officer)
        response = self.client.post(
            f"/api/complaints/{self.complaint.id}/assistant/",
            {"message": "Identify missing information."},
            format="json",
        )
        action = response.data["proposed_actions"][0]
        action_url = (
            f"/api/complaints/{self.complaint.id}/assistant/actions/"
            f"{action['id']}/review/"
        )

        rejected = self.client.post(
            action_url,
            {"decision": "reject"},
            format="json",
        )
        accepted = self.client.post(
            action_url,
            {"decision": "accept"},
            format="json",
        )

        self.assertEqual(rejected.status_code, 200)
        self.assertEqual(rejected.data["reviewed_by_name"], self.officer.username)
        self.assertEqual(accepted.status_code, 400)
        self.assertEqual(CaseTask.objects.count(), 0)

    def test_non_staff_cannot_accept_or_reject_proposed_actions(self):
        self.client.force_authenticate(self.officer)
        response = self.client.post(
            f"/api/complaints/{self.complaint.id}/assistant/",
            {"message": "Please review the case."},
            format="json",
        )
        action = response.data["proposed_actions"][0]

        self.client.force_authenticate(self.complainant)
        denied = self.client.post(
            f"/api/complaints/{self.complaint.id}/assistant/actions/{action['id']}/review/",
            {"decision": "accept"},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)


class InstitutionalRoleAssignmentApiTests(APITestCase):
    def setUp(self):
        self.complainant = User.objects.create_user(
            username="assignment-complainant",
            email="assignment-complainant@example.org",
            password="a-strong-unique-password-482!",
        )
        self.officer = User.objects.create_user(
            username="assignment-officer",
            email="assignment-officer@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.ACC_OFFICER,
        )
        self.investigator = User.objects.create_user(
            username="assigned-investigator",
            email="assigned-investigator@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.INVESTIGATING_OFFICER,
        )
        self.other_investigator = User.objects.create_user(
            username="other-investigator",
            email="other-investigator@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.INVESTIGATING_OFFICER,
        )
        self.system_admin = User.objects.create_user(
            username="platform-admin",
            email="platform-admin@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.SYSTEM_ADMINISTRATOR,
        )
        self.oversight_reader = User.objects.create_user(
            username="oversight-reader",
            email="oversight-reader@example.org",
            password="a-strong-unique-password-482!",
            role=User.Role.OVERSIGHT_READER,
        )
        self.complaint = Complaint.objects.create(
            complainant=self.complainant,
            title="Assigned complaint",
            narrative="Details available only to authorised case participants.",
        )
        self.other_complaint = Complaint.objects.create(
            complainant=self.complainant,
            title="Unassigned complaint",
            narrative="This complaint is outside the investigator's assignment.",
        )

    def test_staff_can_assign_role_compatible_case_team_and_audit_it(self):
        self.client.force_authenticate(self.officer)
        response = self.client.post(
            f"/api/complaints/{self.complaint.id}/assignments/",
            {
                "assignee": self.investigator.id,
                "assignment_role": CaseAssignment.AssignmentRole.INVESTIGATION,
                "notes": "Assigned for investigation.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        assignment = CaseAssignment.objects.get()
        self.assertEqual(assignment.assignee, self.investigator)
        self.assertEqual(assignment.assigned_by, self.officer)
        self.assertTrue(
            self.complaint.audit_logs.filter(
                action="case.assignment_created",
                object_id=str(assignment.id),
            ).exists()
        )

    def test_case_team_access_is_limited_to_active_assignments(self):
        CaseAssignment.objects.create(
            complaint=self.complaint,
            assignee=self.investigator,
            assignment_role=CaseAssignment.AssignmentRole.INVESTIGATION,
            assigned_by=self.officer,
        )
        self.client.force_authenticate(self.investigator)

        cases = self.client.get("/api/complaints/")
        own_case = self.client.get(f"/api/complaints/{self.complaint.id}/")
        other_case = self.client.get(f"/api/complaints/{self.other_complaint.id}/")
        assistant = self.client.get(f"/api/complaints/{self.other_complaint.id}/assistant/")

        self.assertEqual(cases.status_code, 200)
        self.assertEqual([case["id"] for case in cases.data], [self.complaint.id])
        self.assertEqual(own_case.status_code, 200)
        self.assertEqual(other_case.status_code, 404)
        self.assertEqual(assistant.status_code, 404)

    def test_assigned_investigator_can_review_ai_output_only_on_their_case(self):
        output = AIReviewOutput.objects.create(
            complaint=self.complaint,
            output_type=AIReviewOutput.OutputType.SUMMARY,
            generated_by=self.officer,
            content={"summary": "Review required."},
        )
        CaseAssignment.objects.create(
            complaint=self.complaint,
            assignee=self.investigator,
            assignment_role=CaseAssignment.AssignmentRole.INVESTIGATION,
            assigned_by=self.officer,
        )
        self.client.force_authenticate(self.investigator)

        allowed = self.client.post(
            f"/api/complaints/{self.complaint.id}/ai-outputs/{output.id}/review/",
            {
                "decision": AIReviewOutput.Status.APPROVED,
                "review_notes": "Reviewed source material.",
            },
            format="json",
        )
        denied = self.client.post(
            f"/api/complaints/{self.other_complaint.id}/ai-outputs/{output.id}/review/",
            {
                "decision": AIReviewOutput.Status.APPROVED,
                "review_notes": "Attempt to review another case.",
            },
            format="json",
        )

        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(denied.status_code, 404)

    def test_assignment_requires_matching_role_and_active_assignment_is_unique(self):
        self.client.force_authenticate(self.officer)
        assignment_url = f"/api/complaints/{self.complaint.id}/assignments/"
        wrong_role = self.client.post(
            assignment_url,
            {
                "assignee": self.other_investigator.id,
                "assignment_role": CaseAssignment.AssignmentRole.RECONCILIATION,
            },
            format="json",
        )
        self.assertEqual(wrong_role.status_code, 400)

        payload = {
            "assignee": self.investigator.id,
            "assignment_role": CaseAssignment.AssignmentRole.INVESTIGATION,
        }
        created = self.client.post(assignment_url, payload, format="json")
        duplicate = self.client.post(assignment_url, payload, format="json")
        self.assertEqual(created.status_code, 201)
        self.assertEqual(duplicate.status_code, 400)

    def test_ending_assignment_revokes_case_access_and_preserves_audit_history(self):
        assignment = CaseAssignment.objects.create(
            complaint=self.complaint,
            assignee=self.investigator,
            assignment_role=CaseAssignment.AssignmentRole.INVESTIGATION,
            assigned_by=self.officer,
        )
        self.client.force_authenticate(self.officer)
        ended = self.client.post(
            f"/api/complaints/{self.complaint.id}/assignments/{assignment.id}/end/",
            {"end_reason": "Investigation assignment completed."},
            format="json",
        )

        self.assertEqual(ended.status_code, 200)
        assignment.refresh_from_db()
        self.assertFalse(assignment.is_active)
        self.assertEqual(assignment.ended_by, self.officer)
        self.assertIsNotNone(assignment.ended_at)
        self.assertTrue(
            self.complaint.audit_logs.filter(action="case.assignment_ended").exists()
        )

        self.client.force_authenticate(self.investigator)
        denied = self.client.get(f"/api/complaints/{self.complaint.id}/")
        self.assertEqual(denied.status_code, 404)

    def test_case_team_member_cannot_assign_other_users(self):
        self.client.force_authenticate(self.investigator)
        response = self.client.post(
            f"/api/complaints/{self.complaint.id}/assignments/",
            {
                "assignee": self.other_investigator.id,
                "assignment_role": CaseAssignment.AssignmentRole.INVESTIGATION,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_only_assignment_managers_can_list_assignable_team_accounts(self):
        self.client.force_authenticate(self.officer)
        allowed = self.client.get("/api/assignable-staff/")
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(
            [item["id"] for item in allowed.data],
            [self.investigator.id, self.other_investigator.id],
        )

        self.client.force_authenticate(self.investigator)
        denied = self.client.get("/api/assignable-staff/")
        self.assertEqual(denied.status_code, 403)

    def test_technical_admin_and_oversight_have_separate_case_data_access(self):
        self.client.force_authenticate(self.system_admin)
        admin_cases = self.client.get("/api/complaints/")
        admin_detail = self.client.get(f"/api/complaints/{self.complaint.id}/")
        self.assertEqual(admin_cases.status_code, 200)
        self.assertEqual(admin_cases.data, [])
        self.assertEqual(admin_detail.status_code, 404)

        self.client.force_authenticate(self.oversight_reader)
        aggregate = self.client.get("/api/institutional/dashboard/")
        detailed_cases = self.client.get("/api/complaints/")
        self.assertEqual(aggregate.status_code, 200)
        self.assertEqual(detailed_cases.status_code, 200)
        self.assertEqual(detailed_cases.data, [])
