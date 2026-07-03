from pi_schemas.multi_agent import ProcessAnalysisResult, ToolGapAssessment
from tool_registry.proposal_converter import convert_tool_proposal_draft_to_spec
from scripts.demo_agent_generated_tool_proposal import (
    store_agent_generated_tool_proposal,
)
from tests.factories import (
    make_process_analysis_tool_proposal_draft,
    make_process_result_with_tool_gap,
)


def test_agent_draft_converts_to_backend_proposal_spec():
    draft = make_process_analysis_tool_proposal_draft()

    spec = convert_tool_proposal_draft_to_spec(draft)

    assert spec.name == "detect_rework_loops"
    assert spec.input_schema["type"] == "object"
    assert spec.input_schema["properties"]["activity"] == {
        "type": "string",
        "description": "Activity to inspect for repeated occurrences.",
    }
    assert spec.input_schema["required"] == ["activity"]
    assert spec.output_schema["type"] == "object"
    assert spec.output_schema["properties"]["cases"]["type"] == "array"
    assert spec.output_schema["properties"]["count"]["type"] == "integer"
    assert spec.required_evidence[0].value == "event_log"
    assert "Read-only process analysis tool." in spec.safety_constraints
    assert "Does not execute business actions." in spec.safety_constraints
    assert "Does not modify source event logs." in spec.safety_constraints
    assert spec.test_cases[0].name == "detect repeated approval"
    assert spec.test_cases[0].input == {"activity": "Approve Order"}


def test_agent_generated_tool_proposal_is_stored(tmp_path):
    result = store_agent_generated_tool_proposal(
        process_result=make_process_result_with_tool_gap(),
        store_path=tmp_path / "tool_proposals.json",
    )

    assert result["stored"] is True
    assert result["proposal_id"]
    assert result["proposal_status"] == "proposed"
    assert result["proposed_tool_name"] == "detect_rework_loops"
    assert result["validation_report"]["is_valid"] is True


def test_agent_generated_tool_proposal_is_not_stored_without_gap(tmp_path):
    result = store_agent_generated_tool_proposal(
        process_result=ProcessAnalysisResult(status="completed"),
        store_path=tmp_path / "tool_proposals.json",
    )

    assert result["stored"] is False
    assert "did not report a tool gap" in result["reason"]


def test_agent_generated_tool_proposal_is_not_stored_without_draft(tmp_path):
    process_result = ProcessAnalysisResult(
        status="needs_new_tool",
        tool_gap=ToolGapAssessment(is_tool_gap=True),
    )

    result = store_agent_generated_tool_proposal(
        process_result=process_result,
        store_path=tmp_path / "tool_proposals.json",
    )

    assert result["stored"] is False
    assert "proposed_tool_draft" in result["reason"]
