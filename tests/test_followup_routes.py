from pathlib import Path

from orchestration.followup_routes import handle_multi_agent_follow_up_route
from pi_schemas.multi_agent import (
    MultiAgentDiagnosisAnswer,
    PolicyRetrievalResult,
    ProcessAnalysisResult,
    SpecialistOutputs,
    SupervisorNextStep,
    ToolGapAssessment,
    WebEvidenceRequest,
)
from tests.factories import (
    make_process_result_with_tool_gap,
    make_supervisor_answer_store_tool_proposal,
)
from web_evidence.schemas import ExternalWebEvidenceItem, ExternalWebEvidenceResult


def test_followup_route_stores_tool_proposal(tmp_path: Path):
    result = handle_multi_agent_follow_up_route(
        answer=make_supervisor_answer_store_tool_proposal(
            make_process_result_with_tool_gap()
        ),
        proposal_store_path=tmp_path / "tool_proposals.json",
    )

    assert result.handled is True
    assert result.route == "store_tool_proposal"
    assert result.status == "stored"
    assert result.metadata["proposal_id"]
    assert result.metadata["proposed_tool_name"] == "detect_rework_loops"
    assert result.metadata["validation_report"]["is_valid"] is True


def test_followup_route_does_not_store_without_process_result(tmp_path: Path):
    result = handle_multi_agent_follow_up_route(
        answer=make_supervisor_answer_store_tool_proposal(None),
        proposal_store_path=tmp_path / "tool_proposals.json",
    )

    assert result.handled is False
    assert result.route == "store_tool_proposal"
    assert result.status == "failed"


def test_followup_route_does_not_store_without_proposal_draft(tmp_path: Path):
    answer = make_supervisor_answer_store_tool_proposal(
        ProcessAnalysisResult(
            status="needs_new_tool",
            tool_gap=ToolGapAssessment(is_tool_gap=True),
        )
    )

    result = handle_multi_agent_follow_up_route(
        answer=answer,
        proposal_store_path=tmp_path / "tool_proposals.json",
    )

    assert result.handled is False
    assert result.route == "store_tool_proposal"
    assert result.status == "failed"
    assert "proposed_tool_draft" in result.message


def test_followup_route_reports_web_evidence_pending(tmp_path: Path):
    answer = MultiAgentDiagnosisAnswer(
        status="needs_web_evidence",
        summary="External evidence is needed.",
        confidence="low",
        execution_trace_id="trace-456",
        next_step=SupervisorNextStep.REQUEST_WEB_EVIDENCE,
        final_answer_ready=False,
        missing_items=["external shipment delay evidence"],
        specialist_outputs=SpecialistOutputs(
            policy_retrieval=PolicyRetrievalResult(
                status="needs_web_evidence",
                web_evidence_request=WebEvidenceRequest(
                    needs_web_evidence=True,
                    search_objective="Find external shipment delay evidence.",
                ),
            )
        ),
    )

    result = handle_multi_agent_follow_up_route(
        answer=answer,
        proposal_store_path=tmp_path / "tool_proposals.json",
    )

    assert result.handled is True
    assert result.route == "request_web_evidence"
    assert result.status == "pending"
    assert "no web evidence provider was configured" in result.message


def test_followup_route_uses_missing_external_item_as_web_request(tmp_path: Path):
    class FakeProvider:
        def search(self, request):
            return ExternalWebEvidenceResult(
                request=request,
                items=[
                    ExternalWebEvidenceItem(
                        title="source",
                        url="https://example.com",
                        snippet="evidence",
                        proof="supports external cause search",
                    )
                ],
                provider_name="fake",
                status="completed",
            )

    answer = MultiAgentDiagnosisAnswer(
        status="needs_web_evidence",
        summary="Need external evidence.",
        confidence="medium",
        execution_trace_id="trace-1",
        next_step=SupervisorNextStep.REQUEST_WEB_EVIDENCE,
        final_answer_ready=False,
        missing_items=["External logistics delay evidence"],
        specialist_outputs=SpecialistOutputs(
            policy_retrieval=PolicyRetrievalResult(status="needs_clarification")
        ),
    )

    result = handle_multi_agent_follow_up_route(
        answer=answer,
        proposal_store_path=tmp_path / "proposals.json",
        web_evidence_provider=FakeProvider(),
    )

    assert result.status == "completed"
    assert result.metadata["web_evidence_result"]["items"]


def test_followup_route_skips_answer_now(tmp_path: Path):
    answer = MultiAgentDiagnosisAnswer(
        status="answered",
        summary="Answer is ready.",
        confidence="high",
        execution_trace_id="trace-789",
        next_step=SupervisorNextStep.ANSWER_NOW,
        final_answer_ready=True,
    )

    result = handle_multi_agent_follow_up_route(
        answer=answer,
        proposal_store_path=tmp_path / "tool_proposals.json",
    )

    assert result.handled is False
    assert result.route == "none"
    assert result.status == "skipped"
