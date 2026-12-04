from django.utils import timezone


def build_mock_ai_output(complaint):
    evidence_references = [
        {
            "type": "evidence",
            "id": evidence.id,
            "file_name": evidence.original_name,
        }
        for evidence in complaint.evidence.all()
    ]
    history_references = [
        {
            "type": "stage_history",
            "id": history.id,
            "stage": history.stage,
            "action": history.action,
        }
        for history in complaint.stage_history.all()
    ]

    narrative = complaint.narrative.strip()
    summary = narrative[:500] + ("…" if len(narrative) > 500 else "")
    title = complaint.title.strip()
    lane = complaint.handling_lane or "not_yet_screened"

    classification = {
        "suggested_lane": lane,
        "basis": [
            "Complaint title",
            "Complaint narrative",
            "Existing handling lane where available",
        ],
        "confidence": "review_required",
        "human_review_required": True,
    }
    timeline = [
        {
            "type": "complaint_submitted",
            "timestamp": complaint.created_at.isoformat(),
            "source": "Complaint.created_at",
        }
    ]
    timeline.extend(
        {
            "type": history.stage,
            "timestamp": history.created_at.isoformat(),
            "source": f"ComplaintStageHistory:{history.id}",
        }
        for history in complaint.stage_history.all()
    )

    return {
        "summary": {
            "title": title,
            "summary": summary,
            "source_warning": "Mock-generated summary for human review; it does not determine liability or guilt.",
        },
        "classification": classification,
        "timeline": {
            "events": timeline,
            "source_warning": "Timeline items are extracted only from stored complaint and stage history fields.",
        },
    }


def is_mock_integration():
    return True
