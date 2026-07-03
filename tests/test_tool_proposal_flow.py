import json
import subprocess
import sys

import pytest

from scripts.demo_tool_proposal_flow import run_demo_tool_proposal_flow
from tests.factories import make_backend_proposed_analysis_tool_spec
from tool_registry.process_analysis_registry import build_process_analysis_tool_registry
from tool_registry.proposal_exporter import build_tool_spec_draft_from_approved_proposal
from tool_registry.proposal_store import ToolProposalStore
from tool_registry.proposal_validator import validate_process_analysis_tool_proposal
from tool_registry.schemas import (
    EvidenceType,
    ProposalReviewDecision,
    ToolProposalStatus,
    ToolSafetyLevel,
)


def test_valid_process_analysis_tool_proposal_passes_validation():
    report = validate_process_analysis_tool_proposal(
        make_backend_proposed_analysis_tool_spec(),
        build_process_analysis_tool_registry(),
    )

    assert report.is_valid is True
    assert report.issues == []


@pytest.mark.parametrize(
    ("update", "field"),
    [
        ({"name": "get_average_waiting_times"}, "name"),
        ({"required_evidence": []}, "required_evidence"),
        ({"safety_level": ToolSafetyLevel.EXECUTION_LIKE}, "safety_level"),
        ({"test_cases": []}, "test_cases"),
        ({"pseudo_code": "Use subprocess to run a shell command."}, "implementation"),
    ],
)
def test_invalid_process_analysis_tool_proposals_are_rejected(update, field):
    proposal = make_backend_proposed_analysis_tool_spec().model_copy(update=update)

    report = validate_process_analysis_tool_proposal(
        proposal,
        build_process_analysis_tool_registry(),
    )

    assert report.is_valid is False
    assert any(issue.field == field for issue in report.issues)


def test_store_submit_list_get_and_review_transitions(tmp_path):
    registry = build_process_analysis_tool_registry()
    store = ToolProposalStore(tmp_path / "tool_proposals.json")

    record = store.submit_proposal(
        make_backend_proposed_analysis_tool_spec(),
        registry,
    )

    assert record.proposal_id
    assert record.proposal.status == ToolProposalStatus.PROPOSED
    assert record.validation_report["is_valid"] is True
    assert store.list_proposals()[0].proposal_id == record.proposal_id
    assert store.get_proposal(record.proposal_id).proposal.name == "detect_rework_loops"

    approved = store.add_review(
        record.proposal_id,
        reviewer="human_reviewer",
        decision=ProposalReviewDecision.APPROVE,
        comment="Safe read-only analysis proposal.",
    )
    assert approved.proposal.status == ToolProposalStatus.APPROVED

    rejected_record = store.submit_proposal(
        make_backend_proposed_analysis_tool_spec("detect_rework_loops_v2"),
        registry,
    )
    rejected = store.add_review(
        rejected_record.proposal_id,
        reviewer="human_reviewer",
        decision=ProposalReviewDecision.REJECT,
        comment="Not enough detail.",
    )
    assert rejected.proposal.status == ToolProposalStatus.REJECTED

    revision_record = store.submit_proposal(
        make_backend_proposed_analysis_tool_spec("detect_rework_loops_v3"),
        registry,
    )
    needs_revision = store.add_review(
        revision_record.proposal_id,
        reviewer="human_reviewer",
        decision=ProposalReviewDecision.REQUEST_REVISION,
        comment="Add clearer test cases.",
    )
    assert needs_revision.proposal.status == ToolProposalStatus.NEEDS_REVISION


def test_approved_proposal_exports_disabled_tool_spec_draft(tmp_path):
    registry = build_process_analysis_tool_registry()
    store = ToolProposalStore(tmp_path / "tool_proposals.json")
    stored = store.submit_proposal(make_backend_proposed_analysis_tool_spec(), registry)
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
    assert payload["tool_spec"]["required_evidence"] == [EvidenceType.EVENT_LOG.value]
    assert payload["tool_spec"]["is_enabled"] is False
    assert payload["handler_required"] is True
    assert payload["registration_allowed"] is False


def test_non_approved_proposal_cannot_be_exported(tmp_path):
    registry = build_process_analysis_tool_registry()
    store = ToolProposalStore(tmp_path / "tool_proposals.json")
    stored = store.submit_proposal(make_backend_proposed_analysis_tool_spec(), registry)

    with pytest.raises(ValueError):
        build_tool_spec_draft_from_approved_proposal(stored)


def test_demo_tool_proposal_flow_output(tmp_path):
    result = run_demo_tool_proposal_flow(
        store_path=tmp_path / "tool_proposals.json"
    )
    draft = result["tool_spec_draft"]

    assert result["proposal_status"] == "approved"
    assert result["validation_report"]["is_valid"] is True
    assert result["review_count"] == 1
    assert draft["tool_spec"]["name"] == "detect_rework_loops"
    assert draft["tool_spec"]["is_enabled"] is False
    assert draft["handler_required"] is True
    assert draft["registration_allowed"] is False
    assert "does not execute proposed code" in result["safety_note"]


def test_demo_tool_proposal_flow_script_json_output(tmp_path):
    store_path = tmp_path / "tool_proposals.json"

    completed = subprocess.run(
        [
            sys.executable,
            "scripts/demo_tool_proposal_flow.py",
            "--store-path",
            str(store_path),
            "--reset",
            "--json",
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    result = json.loads(completed.stdout)

    assert result["proposal_status"] == "approved"
    assert result["validation_report"]["is_valid"] is True
    assert result["tool_spec_draft"]["tool_spec"]["is_enabled"] is False
