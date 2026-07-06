from orchestration.final_answer_composer import build_final_answer_prompt
from orchestration.final_answer_context import build_final_answer_evidence_context
from orchestration.followup_routes import FollowUpRouteResult
from pi_agents.multi_agent_agents import final_answer_agent
from pi_schemas.multi_agent import MultiAgentDiagnosisAnswer, SupervisorNextStep
from web_evidence.schemas import (
    ExternalWebEvidenceItem,
    ExternalWebEvidenceResult,
    ExternalWebSearchRequest,
)


def make_initial_answer() -> MultiAgentDiagnosisAnswer:
    return MultiAgentDiagnosisAnswer(
        status="needs_web_evidence",
        summary="External evidence is needed to contextualize shipment delay causes.",
        policy_finding="Internal policy defines SLA thresholds but not root causes.",
        confidence="low",
        execution_trace_id="trace-test",
        next_step=SupervisorNextStep.REQUEST_WEB_EVIDENCE,
        final_answer_ready=False,
        missing_items=["external shipment delay evidence"],
    )


def make_external_web_evidence() -> ExternalWebEvidenceResult:
    return ExternalWebEvidenceResult(
        request=ExternalWebSearchRequest(
            query="shipment delay causes warehouse fulfillment",
            objective="Find external shipment delay root causes.",
            reason_internal_evidence_is_insufficient=(
                "Internal policy only defines SLA thresholds."
            ),
            required_source_type="reputable logistics source",
        ),
        items=[
            ExternalWebEvidenceItem(
                title="Example logistics source",
                url="https://example.com/shipment-delay",
                source_name="Example Logistics",
                snippet=(
                    "Shipment delays can be caused by warehouse capacity, "
                    "inventory visibility, carrier disruption, and documentation issues."
                ),
                proof=(
                    "The source directly discusses operational causes of shipment delays."
                ),
                citation_label="example-logistics-delay",
            )
        ],
        provider_name="mock_web_provider",
        status="completed",
    )


def make_web_followup_result() -> FollowUpRouteResult:
    return FollowUpRouteResult(
        handled=True,
        route="request_web_evidence",
        status="completed",
        message="External web evidence retrieved.",
        metadata={
            "web_evidence_result": make_external_web_evidence().model_dump(
                mode="json"
            ),
        },
    )


def test_build_final_answer_context_with_external_web_evidence():
    context = build_final_answer_evidence_context(
        initial_answer=make_initial_answer(),
        followup_result=make_web_followup_result(),
    )

    assert context.ready_for_final_answer is True
    assert context.external_web_evidence is not None
    assert context.external_web_evidence.items[0].source_type == "external_web"
    assert "external_web" in context.evidence_types_available
    assert context.missing_items == []


def test_build_final_answer_context_without_followup_result():
    context = build_final_answer_evidence_context(
        initial_answer=make_initial_answer(),
        followup_result=None,
    )

    assert context.ready_for_final_answer is False
    assert context.external_web_evidence is None
    assert context.missing_items == ["external shipment delay evidence"]


def test_build_final_answer_prompt_includes_external_web_evidence():
    context = build_final_answer_evidence_context(
        initial_answer=make_initial_answer(),
        followup_result=make_web_followup_result(),
    )

    prompt = build_final_answer_prompt(context)

    assert "external_web" in prompt
    assert "example-logistics-delay" in prompt
    assert "provider_metadata.web_search_sources" in prompt
    assert "external_web evidence is contextual support only" in prompt


def test_final_answer_agent_contract_mentions_evidence_separation():
    instructions = final_answer_agent.instructions.lower()

    assert "external_web" in instructions
    assert "event-log" in instructions or "event_log" in instructions
    assert "policy" in instructions
    assert "do not invent" in instructions
    assert "do not claim that any proposed action was executed" in instructions


def test_final_answer_agent_mentions_external_evidence_attribution():
    instructions = final_answer_agent.instructions.lower()

    assert "citation_label" in instructions or "source_name" in instructions
    assert "external_web evidence provides general external context" in instructions
    assert "does not prove what happened" in instructions
