import pytest
from pydantic import ValidationError



from tool_registry.process_analysis_registry import build_process_analysis_tool_registry
from tool_registry.proposal_validator import validate_process_analysis_tool_proposal
from tool_registry.schemas import (
    ApprovalRequirement,
    EvidenceType,
    ProposedAnalysisToolSpec,
    ProposedToolTestCase,
    ToolSafetyLevel,
)

def make_valid_proposal() -> ProposedAnalysisToolSpec:
    return ProposedAnalysisToolSpec(
        name="detect_rework_loops",
        description="Detect repeated activity loops within cases.",
        rationale=(
            "Rework loops can indicate process inefficiency and should be analyzed "
            "as a read-only event-log pattern."
        ),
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
        approval_requirement=ApprovalRequirement.NONE,
        safety_level=ToolSafetyLevel.READ_ONLY,
        safety_constraints=[
            "Read-only process analysis tool.",
            "Does not execute business actions.",
            "Does not modify source event logs.",
        ],
        pseudo_code=(
            "For each case, count repeated occurrences of the selected activity "
            "and return cases where the count is greater than one."
        ),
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


def test_valid_process_analysis_tool_proposal_passes_validation():
    registry = build_process_analysis_tool_registry()
    proposal = make_valid_proposal()

    report = validate_process_analysis_tool_proposal(proposal, registry)

    assert report.is_valid is True
    assert report.issues == []


def test_duplicate_tool_name_is_rejected():
    registry = build_process_analysis_tool_registry()
    proposal = make_valid_proposal().model_copy(
        update={"name": "get_average_waiting_times"}
    )

    report = validate_process_analysis_tool_proposal(proposal, registry)

    assert report.is_valid is False
    assert any(issue.field == "name" for issue in report.issues)


def test_missing_event_log_evidence_is_rejected():
    registry = build_process_analysis_tool_registry()
    proposal = make_valid_proposal().model_copy(
        update={"required_evidence": []}
    )

    report = validate_process_analysis_tool_proposal(proposal, registry)

    assert report.is_valid is False
    assert any(issue.field == "required_evidence" for issue in report.issues)


def test_non_read_only_proposal_is_rejected():
    registry = build_process_analysis_tool_registry()
    proposal = make_valid_proposal().model_copy(
        update={"safety_level": ToolSafetyLevel.EXECUTION_LIKE}
    )

    report = validate_process_analysis_tool_proposal(proposal, registry)

    assert report.is_valid is False
    assert any(issue.field == "safety_level" for issue in report.issues)


def test_missing_test_cases_is_rejected():
    registry = build_process_analysis_tool_registry()
    proposal = make_valid_proposal().model_copy(update={"test_cases": []})

    report = validate_process_analysis_tool_proposal(proposal, registry)

    assert report.is_valid is False
    assert any(issue.field == "test_cases" for issue in report.issues)


def test_prohibited_implementation_terms_are_rejected():
    registry = build_process_analysis_tool_registry()
    proposal = make_valid_proposal().model_copy(
        update={"pseudo_code": "Use subprocess to run a shell command."}
    )

    report = validate_process_analysis_tool_proposal(proposal, registry)

    assert report.is_valid is False
    assert any(issue.field == "implementation" for issue in report.issues)


def test_invalid_tool_name_fails_schema_validation():
    valid = make_valid_proposal().model_dump()
    valid["name"] = "Bad Tool Name"

    with pytest.raises(ValidationError):
        ProposedAnalysisToolSpec(**valid)