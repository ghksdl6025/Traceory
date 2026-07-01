import pytest

from tool_registry.process_analysis_registry import build_process_analysis_tool_registry
from tool_registry.proposal_store import ToolProposalStore
from tool_registry.schemas import (
    EvidenceType,
    ProposalReviewDecision,
    ProposedAnalysisToolSpec,
    ProposedToolTestCase,
    ToolProposalStatus,
)


def make_valid_proposal() -> ProposedAnalysisToolSpec:
    return ProposedAnalysisToolSpec(
        name="detect_rework_loops",
        description="Detect repeated activity loops within cases.",
        rationale="Rework loops can indicate process inefficiency.",
        input_schema={
            "type": "object",
            "properties": {
                "activity": {"type": "string"},
            },
            "required": ["activity"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "cases": {"type": "array"},
                "count": {"type": "integer"},
            },
        },
        required_evidence=[EvidenceType.EVENT_LOG],
        safety_constraints=[
            "Read-only process analysis tool.",
            "Does not execute business actions.",
            "Does not modify source event logs.",
        ],
        test_cases=[
            ProposedToolTestCase(
                name="detect repeated approval",
                input={"activity": "Approve Order"},
                expected_output_description=(
                    "Returns cases where Approve Order appears more than once."
                ),
            )
        ],
    )


def test_submit_valid_proposal_stores_validation_report(tmp_path):
    registry = build_process_analysis_tool_registry()
    store = ToolProposalStore(tmp_path / "tool_proposals.json")

    record = store.submit_proposal(make_valid_proposal(), registry)

    assert record.proposal_id
    assert record.proposal.status == ToolProposalStatus.PROPOSED
    assert record.validation_report["is_valid"] is True
    assert record.validation_report["issues"] == []

    stored_records = store.list_proposals()

    assert len(stored_records) == 1
    assert stored_records[0].proposal_id == record.proposal_id


def test_submit_invalid_proposal_marks_needs_revision(tmp_path):
    registry = build_process_analysis_tool_registry()
    store = ToolProposalStore(tmp_path / "tool_proposals.json")

    invalid_proposal = make_valid_proposal().model_copy(
        update={"required_evidence": []}
    )

    record = store.submit_proposal(invalid_proposal, registry)

    assert record.proposal.status == ToolProposalStatus.NEEDS_REVISION
    assert record.validation_report["is_valid"] is False
    assert any(
        issue["field"] == "required_evidence"
        for issue in record.validation_report["issues"]
    )


def test_add_approve_review_updates_status(tmp_path):
    registry = build_process_analysis_tool_registry()
    store = ToolProposalStore(tmp_path / "tool_proposals.json")

    record = store.submit_proposal(make_valid_proposal(), registry)

    updated = store.add_review(
        record.proposal_id,
        reviewer="human_reviewer",
        decision=ProposalReviewDecision.APPROVE,
        comment="Looks safe and useful.",
    )

    assert updated.proposal.status == ToolProposalStatus.APPROVED
    assert len(updated.reviews) == 1
    assert updated.reviews[0].reviewer == "human_reviewer"
    assert updated.reviews[0].decision == ProposalReviewDecision.APPROVE

    reloaded = store.get_proposal(record.proposal_id)

    assert reloaded.proposal.status == ToolProposalStatus.APPROVED
    assert len(reloaded.reviews) == 1


def test_add_reject_review_updates_status(tmp_path):
    registry = build_process_analysis_tool_registry()
    store = ToolProposalStore(tmp_path / "tool_proposals.json")

    record = store.submit_proposal(make_valid_proposal(), registry)

    updated = store.add_review(
        record.proposal_id,
        reviewer="human_reviewer",
        decision=ProposalReviewDecision.REJECT,
        comment="Too vague for implementation.",
    )

    assert updated.proposal.status == ToolProposalStatus.REJECTED


def test_add_request_revision_review_updates_status(tmp_path):
    registry = build_process_analysis_tool_registry()
    store = ToolProposalStore(tmp_path / "tool_proposals.json")

    record = store.submit_proposal(make_valid_proposal(), registry)

    updated = store.add_review(
        record.proposal_id,
        reviewer="human_reviewer",
        decision=ProposalReviewDecision.REQUEST_REVISION,
        comment="Add more precise output schema.",
    )

    assert updated.proposal.status == ToolProposalStatus.NEEDS_REVISION


def test_unknown_proposal_id_raises_key_error(tmp_path):
    store = ToolProposalStore(tmp_path / "tool_proposals.json")

    with pytest.raises(KeyError):
        store.get_proposal("missing-id")

    with pytest.raises(KeyError):
        store.add_review(
            "missing-id",
            reviewer="human_reviewer",
            decision=ProposalReviewDecision.REJECT,
            comment="Missing.",
        )