import pytest

from tool_registry.process_analysis_registry import build_process_analysis_tool_registry
from tool_registry.proposal_exporter import (
    build_tool_spec_draft_from_approved_proposal,
)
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


def test_build_tool_spec_draft_from_approved_proposal(tmp_path):
    registry = build_process_analysis_tool_registry()
    store = ToolProposalStore(tmp_path / "tool_proposals.json")

    stored = store.submit_proposal(make_valid_proposal(), registry)
    approved = store.add_review(
        stored.proposal_id,
        reviewer="human_reviewer",
        decision=ProposalReviewDecision.APPROVE,
        comment="Safe and useful as a read-only analysis tool.",
    )

    draft = build_tool_spec_draft_from_approved_proposal(approved)

    assert draft.proposal_id == approved.proposal_id
    assert draft.handler_required is True
    assert draft.registration_allowed is False

    assert draft.tool_spec.name == "detect_rework_loops"
    assert draft.tool_spec.description == "Detect repeated activity loops within cases."
    assert draft.tool_spec.required_evidence == [EvidenceType.EVENT_LOG]
    assert draft.tool_spec.is_enabled is False

    assert any("No executable handler" in note for note in draft.notes)
    assert any("Do not register or execute" in note for note in draft.notes)


def test_non_approved_proposal_cannot_be_exported(tmp_path):
    registry = build_process_analysis_tool_registry()
    store = ToolProposalStore(tmp_path / "tool_proposals.json")

    stored = store.submit_proposal(make_valid_proposal(), registry)

    assert stored.proposal.status == ToolProposalStatus.PROPOSED

    with pytest.raises(ValueError):
        build_tool_spec_draft_from_approved_proposal(stored)


def test_rejected_proposal_cannot_be_exported(tmp_path):
    registry = build_process_analysis_tool_registry()
    store = ToolProposalStore(tmp_path / "tool_proposals.json")

    stored = store.submit_proposal(make_valid_proposal(), registry)
    rejected = store.add_review(
        stored.proposal_id,
        reviewer="human_reviewer",
        decision=ProposalReviewDecision.REJECT,
        comment="Not enough detail.",
    )

    assert rejected.proposal.status == ToolProposalStatus.REJECTED

    with pytest.raises(ValueError):
        build_tool_spec_draft_from_approved_proposal(rejected)


def test_exported_tool_spec_draft_is_json_serializable(tmp_path):
    registry = build_process_analysis_tool_registry()
    store = ToolProposalStore(tmp_path / "tool_proposals.json")

    stored = store.submit_proposal(make_valid_proposal(), registry)
    approved = store.add_review(
        stored.proposal_id,
        reviewer="human_reviewer",
        decision=ProposalReviewDecision.APPROVE,
        comment="Approved for implementation planning.",
    )

    draft = build_tool_spec_draft_from_approved_proposal(approved)
    payload = draft.model_dump(mode="json")

    assert payload["proposal_id"] == approved.proposal_id
    assert payload["tool_spec"]["name"] == "detect_rework_loops"
    assert payload["tool_spec"]["is_enabled"] is False
    assert payload["handler_required"] is True
    assert payload["registration_allowed"] is False