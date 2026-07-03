from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(PROJECT_ROOT))

from orchestration.final_answer_context import build_final_answer_evidence_context
from orchestration.followup_routes import FollowUpRouteResult
from pi_schemas.multi_agent import MultiAgentDiagnosisAnswer, SupervisorNextStep
from web_evidence.schemas import (
    ExternalWebEvidenceItem,
    ExternalWebEvidenceResult,
    ExternalWebSearchRequest,
)


def make_initial_answer() -> MultiAgentDiagnosisAnswer:
    return MultiAgentDiagnosisAnswer(
        status="needs_web_evidence",
        summary="External evidence is needed.",
        confidence="low",
        execution_trace_id="trace-test",
        next_step=SupervisorNextStep.REQUEST_WEB_EVIDENCE,
        final_answer_ready=False,
        missing_items=["external evidence"],
    )


def make_web_evidence_result() -> ExternalWebEvidenceResult:
    request = ExternalWebSearchRequest(
        query="shipment delay causes",
        objective="Find shipment delay causes.",
        reason_internal_evidence_is_insufficient=(
            "Internal policy only defines SLA thresholds."
        ),
        required_source_type="reputable logistics source",
    )

    return ExternalWebEvidenceResult(
        request=request,
        items=[
            ExternalWebEvidenceItem(
                title="Example source",
                url="https://example.com/shipment-delay",
                source_name="Example",
                snippet="Shipment delays may be caused by warehouse and carrier issues.",
                proof="The source directly discusses shipment delay causes.",
                citation_label="example-delay-source",
            )
        ],
        provider_name="mock_provider",
        status="completed",
    )


def test_build_final_answer_context_with_external_web_evidence():
    initial_answer = make_initial_answer()
    web_result = make_web_evidence_result()

    followup_result = FollowUpRouteResult(
        handled=True,
        route="request_web_evidence",
        status="completed",
        message="External web evidence retrieved.",
        metadata={
            "web_evidence_result": web_result.model_dump(mode="json"),
        },
    )

    context = build_final_answer_evidence_context(
        initial_answer=initial_answer,
        followup_result=followup_result,
    )

    assert context.ready_for_final_answer is True
    assert context.external_web_evidence is not None
    assert context.external_web_evidence.items[0].source_type == "external_web"
    assert "external_web" in context.evidence_types_available
    assert context.missing_items == []


def test_build_final_answer_context_without_followup_result():
    initial_answer = make_initial_answer()

    context = build_final_answer_evidence_context(
        initial_answer=initial_answer,
        followup_result=None,
    )

    assert context.ready_for_final_answer is False
    assert context.external_web_evidence is None
    assert context.missing_items == ["external evidence"]