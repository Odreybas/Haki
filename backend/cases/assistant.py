def answer_case_question(complaint, question):
    evidence = list(complaint.evidence.all())
    categories = {item.category for item in evidence}
    source_references = [
        {
            "type": "complaint",
            "id": complaint.id,
            "reference": complaint.reference,
            "fields": ["title", "narrative", "status", "handling_lane"],
        }
    ]
    source_references.extend(
        {
            "type": "document",
            "id": item.id,
            "name": item.original_name,
            "category": item.category,
        }
        for item in evidence
    )
    source_references.extend(
        {
            "type": "activity",
            "id": item.id,
            "action": item.action,
            "stage": item.stage,
            "created_at": item.created_at.isoformat(),
        }
        for item in complaint.stage_history.all()
    )

    missing_information = []
    if not complaint.advocate_id:
        missing_information.append(
            "The complaint record does not identify a linked advocate."
        )
    if not complaint.narrative.strip():
        missing_information.append(
            "The complaint narrative is blank; request a factual account."
        )

    missing_documents = []
    required_document_categories = {
        "complaint": "A complaint document",
        "advocate_response": "An advocate response",
        "supporting_evidence": "Supporting evidence",
    }
    for category, label in required_document_categories.items():
        if category not in categories:
            missing_documents.append(
                f"No {label.lower()} is recorded among the uploaded documents."
            )

    suggested_actions = []
    if missing_documents or missing_information:
        suggested_actions.append(
            {
                "kind": "task",
                "title": "Review missing information and documents",
                "payload": {
                    "title": "Review missing information and documents",
                    "description": (
                        "Review the assistant's identified gaps and decide whether "
                        "to request information or documents. No deadline is set."
                    ),
                    "due_at": None,
                },
                "source_references": source_references[:],
            }
        )
        suggested_actions.append(
            {
                "kind": "document_checklist",
                "title": "Confirm the case document checklist",
                "payload": {
                    "items": missing_documents,
                    "draft": True,
                },
                "source_references": source_references[:],
            }
        )

    response_content = {
        "summary": {
            "title": complaint.title,
            "status": complaint.get_status_display(),
            "lane": complaint.get_handling_lane_display() or "Not yet classified",
            "text": complaint.narrative[:700] or "No narrative is recorded.",
        },
        "missing_information": missing_information,
        "missing_documents": missing_documents,
        "suggested_next_actions": [
            "Confirm the missing items with an authorised officer.",
            "Review the uploaded documents and case history before taking action.",
        ],
        "limitations": [
            "This is a deterministic mock assistant, not a real AI provider.",
            "It does not establish facts, guilt, liability, or statutory deadlines.",
            "Suggested work is a draft and requires authorised human review.",
        ],
    }
    body = (
        f"Case {complaint.reference}: {complaint.title}\n\n"
        f"Summary: {response_content['summary']['text']}\n\n"
        f"Missing information: {'; '.join(missing_information) or 'No obvious missing fields in the stored complaint.'}\n\n"
        f"Missing documents: {'; '.join(missing_documents) or 'No gaps identified in the basic checklist.'}\n\n"
        "These are review prompts based only on records currently stored in HAKI. "
        "They are not legal findings or deadlines."
    )
    if question.strip():
        body = f"{body}\n\nYour question: {question.strip()}"

    return {
        "body": body,
        "content": response_content,
        "source_references": source_references,
        "suggested_actions": suggested_actions,
    }
