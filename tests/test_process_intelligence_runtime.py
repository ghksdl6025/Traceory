from pathlib import Path

import pytest

from orchestration.followup_routes import FollowUpRouteResult
from orchestration.action_governance import enforce_governance_and_consistency
import orchestration.process_intelligence_runtime as runtime
from pi_schemas.multi_agent import (
    ActionProposal,
    MultiAgentDiagnosisAnswer,
    PolicyRetrievalResult,
    ProcessAnalysisResult,
    RiskAssessment,
    SpecialistOutputs,
    SupervisorNextStep,
    ToolGapAssessment,
    WebEvidenceRequest,
)
from tests.factories import make_process_analysis_tool_proposal_draft
from tests.test_custom_function_validator import make_generated
from tool_registry.process_analysis_registry import build_process_analysis_tool_registry
from tool_registry.proposal_store import ToolProposalStore
from tests.factories import make_backend_proposed_analysis_tool_spec


def make_answer(
    *,
    next_step: SupervisorNextStep = SupervisorNextStep.ANSWER_NOW,
    final_answer_ready: bool = True,
    status: str = "answered",
) -> MultiAgentDiagnosisAnswer:
    return MultiAgentDiagnosisAnswer(
        status=status,
        summary="Initial answer.",
        confidence="medium",
        execution_trace_id="trace-test",
        next_step=next_step,
        final_answer_ready=final_answer_ready,
    )


def make_action_answer(
    *,
    next_step: SupervisorNextStep = SupervisorNextStep.ANSWER_NOW,
    status: str = "answered",
) -> MultiAgentDiagnosisAnswer:
    return MultiAgentDiagnosisAnswer(
        status=status,
        summary="A follow-up action is recommended for delayed shipments.",
        confidence="medium",
        execution_trace_id="trace-action",
        proposed_action=ActionProposal(
            action_type="create_follow_up_task",
            action_description="Create a follow-up task for delayed shipments.",
            target_object="delayed_shipment_cases",
            required_inputs=["case_id", "delay_reason"],
            execution_mode="requires_human_approval",
            reason="Operational follow-up requires human approval.",
        ),
        risk_assessment=RiskAssessment(
            customer_or_order_data_exposed=True,
            permission_required=True,
            human_approval_required=True,
            audit_log_required=True,
            risk_level="medium",
            risk_flags=["human_approval_required"],
            reason="Shipment/order data may be exposed.",
        ),
        next_step=next_step,
        final_answer_ready=False,
    )


def test_governance_does_not_rewrite_domain_findings():
    answer = make_answer().model_copy(
        update={
            "summary": (
                "Yes, the approval-related flow looks slow. "
                "This is above the documented 24-hour approval SLA, but the event-log "
                "evidence shows 19.0 hours into approval."
            ),
            "process_finding": (
                "Bottleneck transition: Create Order -> Approve Order at 19.0h. "
                "Approve Order -> Ship Goods is 39.0h."
            ),
            "policy_finding": "Orders should normally be approved within 24 hours after creation.",
        }
    )

    corrected = enforce_governance_and_consistency(answer)

    assert corrected.summary == answer.summary


@pytest.mark.asyncio
async def test_answer_now_returns_without_followup(monkeypatch, tmp_path: Path):
    answer = make_answer()

    async def fake_flow(**kwargs):
        return {"agentic_answer": answer}

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)

    result = await runtime.run_process_intelligence_runtime(
        user_input="question",
        proposal_store_path=tmp_path / "proposals.json",
    )

    assert result.runtime_status == "answered_without_followup"
    assert result.final_answer == answer
    assert result.followup_result is None
    assert result.runtime_events
    assert "Follow-up route skipped" in [event.activity for event in result.runtime_events]


@pytest.mark.asyncio
async def test_runtime_normalizes_action_answer_to_approval_pending(monkeypatch, tmp_path: Path):
    answer = make_action_answer()

    async def fake_flow(**kwargs):
        return {"agentic_answer": answer}

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)

    result = await runtime.run_process_intelligence_runtime(
        user_input="please trigger a safe follow-up",
        proposal_store_path=tmp_path / "proposals.json",
        approval_decision="skip",
        approval_log_path=tmp_path / "approvals.jsonl",
        action_execution_log_path=tmp_path / "executions.jsonl",
    )

    activities = [event.activity for event in result.runtime_events]
    assert result.runtime_status == "approval_pending"
    assert result.approval_required is True
    assert result.approval_request.status == "pending"
    assert result.action_execution_result is None
    assert result.final_answer_context.approval_request.status == "pending"
    assert result.final_answer_context.action_execution_result is None
    assert result.final_answer_context.ready_for_final_answer is False
    assert result.simulation_executed is False
    assert result.business_action_executed is False
    assert result.initial_answer.next_step == SupervisorNextStep.REQUEST_HUMAN_APPROVAL
    assert "Approval requested" in activities
    assert "Approval pending" in activities


@pytest.mark.asyncio
async def test_runtime_suppresses_unrequested_action_proposal(monkeypatch, tmp_path: Path):
    answer = make_action_answer()

    async def fake_flow(**kwargs):
        return {"agentic_answer": answer}

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)

    result = await runtime.run_process_intelligence_runtime(
        user_input="is the approval step taking too long?",
        proposal_store_path=tmp_path / "proposals.json",
        approval_log_path=tmp_path / "approvals.jsonl",
        action_execution_log_path=tmp_path / "executions.jsonl",
    )

    assert result.runtime_status == "answered_without_followup"
    assert result.initial_answer.proposed_action is None
    assert result.initial_answer.risk_assessment is None
    assert result.approval_required is False
    assert result.business_action_executed is False


@pytest.mark.asyncio
async def test_runtime_rejected_approval_does_not_execute(monkeypatch, tmp_path: Path):
    answer = make_action_answer(next_step=SupervisorNextStep.REQUEST_HUMAN_APPROVAL)

    async def fake_flow(**kwargs):
        return {"agentic_answer": answer}

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)

    result = await runtime.run_process_intelligence_runtime(
        user_input="please trigger a safe follow-up",
        proposal_store_path=tmp_path / "proposals.json",
        approval_decision="reject",
        approval_log_path=tmp_path / "approvals.jsonl",
        action_execution_log_path=tmp_path / "executions.jsonl",
    )

    activities = [event.activity for event in result.runtime_events]
    assert result.runtime_status == "approval_rejected"
    assert result.approval_request.status == "rejected"
    assert result.action_execution_result is None
    assert result.final_answer_context.approval_request.status == "rejected"
    assert result.final_answer_context.action_execution_result is None
    assert result.final_answer_context.ready_for_final_answer is True
    assert result.simulation_executed is False
    assert result.business_action_executed is False
    assert "Approval decision recorded" in activities
    assert "Approval rejected" in activities


@pytest.mark.asyncio
async def test_runtime_approved_approval_runs_simulation_only(monkeypatch, tmp_path: Path):
    answer = make_action_answer(next_step=SupervisorNextStep.REQUEST_HUMAN_APPROVAL)

    async def fake_flow(**kwargs):
        return {"agentic_answer": answer}

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)

    result = await runtime.run_process_intelligence_runtime(
        user_input="please trigger a safe follow-up",
        proposal_store_path=tmp_path / "proposals.json",
        approval_decision="approve",
        approval_log_path=tmp_path / "approvals.jsonl",
        action_execution_log_path=tmp_path / "executions.jsonl",
    )

    activities = [event.activity for event in result.runtime_events]
    assert result.runtime_status == "answered_after_approval"
    assert result.approval_request.status == "approved"
    assert result.action_execution_result.status == "simulated_completed"
    assert result.final_answer_context.approval_request.status == "approved"
    assert result.final_answer_context.action_execution_result.status == "simulated_completed"
    assert "simulated_action" in result.final_answer_context.evidence_types_available
    assert result.action_execution_result.simulation_only is True
    assert result.action_execution_result.real_execution_performed is False
    assert result.action_execution_result.business_action_executed is False
    assert result.simulation_executed is True
    assert result.business_action_executed is False
    assert "Simulation action execution started" in activities
    assert "Simulation action execution completed" in activities
    assert "No real business action was executed" in result.final_answer.summary


@pytest.mark.asyncio
async def test_web_evidence_completed_composes_final_answer(monkeypatch, tmp_path: Path):
    initial = make_answer(
        next_step=SupervisorNextStep.REQUEST_WEB_EVIDENCE,
        final_answer_ready=False,
        status="needs_web_evidence",
    )
    final = make_answer()

    async def fake_flow(**kwargs):
        return {"agentic_answer": initial}

    def fake_followup(**kwargs):
        return FollowUpRouteResult(
            handled=True,
            route="request_web_evidence",
            status="completed",
            message="done",
            metadata={},
        )

    async def fake_compose(context):
        assert context.initial_answer == initial
        return final

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)
    monkeypatch.setattr(runtime, "handle_multi_agent_follow_up_route", fake_followup)
    monkeypatch.setattr(runtime, "compose_final_answer_from_context", fake_compose)

    result = await runtime.run_process_intelligence_runtime(
        user_input="question",
        proposal_store_path=tmp_path / "proposals.json",
        web_evidence_provider=object(),
    )

    assert result.runtime_status == "answered_after_followup"
    assert result.final_answer == final
    assert result.final_answer_context is not None
    activities = [event.activity for event in result.runtime_events]
    assert "Follow-up route started" in activities
    assert "Follow-up route completed" in activities
    assert "Web evidence requested" in activities
    assert "Web evidence retrieved" in activities
    assert "Final answer composer completed" in activities


@pytest.mark.asyncio
async def test_web_evidence_next_step_routes_even_if_answer_marked_ready(monkeypatch, tmp_path: Path):
    initial = make_answer(
        next_step=SupervisorNextStep.REQUEST_WEB_EVIDENCE,
        final_answer_ready=True,
        status="needs_web_evidence",
    )
    final = make_answer()
    route_calls = []

    async def fake_flow(**kwargs):
        return {"agentic_answer": initial}

    def fake_followup(**kwargs):
        route_calls.append(kwargs)
        return FollowUpRouteResult(
            handled=True,
            route="request_web_evidence",
            status="completed",
            message="done",
            metadata={},
        )

    async def fake_compose(context):
        return final

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)
    monkeypatch.setattr(runtime, "handle_multi_agent_follow_up_route", fake_followup)
    monkeypatch.setattr(runtime, "compose_final_answer_from_context", fake_compose)

    result = await runtime.run_process_intelligence_runtime(
        user_input="question",
        proposal_store_path=tmp_path / "proposals.json",
        web_evidence_provider=object(),
    )

    assert route_calls
    assert result.runtime_status == "answered_after_followup"
    assert result.final_answer == final


@pytest.mark.asyncio
async def test_runtime_repairs_declared_web_evidence_contract(monkeypatch, tmp_path: Path):
    initial = make_answer(
        next_step=SupervisorNextStep.ANSWER_NOW,
        final_answer_ready=True,
        status="needs_web_evidence",
    ).model_copy(
        update={
            "specialist_outputs": SpecialistOutputs(
                policy_retrieval=PolicyRetrievalResult(
                    status="needs_web_evidence",
                    web_evidence_request=WebEvidenceRequest(
                        needs_web_evidence=True,
                        search_objective="Find external shipment delay causes.",
                        why_internal_evidence_is_insufficient="Internal evidence is not external.",
                        required_source_type="logistics source",
                    ),
                )
            )
        }
    )
    final = make_answer()
    route_calls = []

    async def fake_flow(**kwargs):
        return {"agentic_answer": initial}

    def fake_followup(**kwargs):
        route_calls.append(kwargs)
        assert kwargs["answer"].next_step == SupervisorNextStep.REQUEST_WEB_EVIDENCE
        return FollowUpRouteResult(
            handled=True,
            route="request_web_evidence",
            status="completed",
            message="done",
            metadata={},
        )

    async def fake_compose(context):
        return final

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)
    monkeypatch.setattr(runtime, "handle_multi_agent_follow_up_route", fake_followup)
    monkeypatch.setattr(runtime, "compose_final_answer_from_context", fake_compose)

    result = await runtime.run_process_intelligence_runtime(
        user_input="question",
        proposal_store_path=tmp_path / "proposals.json",
        web_evidence_provider=object(),
    )

    assert route_calls
    assert result.initial_answer.next_step == SupervisorNextStep.REQUEST_WEB_EVIDENCE
    assert result.initial_answer.final_answer_ready is False
    assert result.runtime_status == "answered_after_followup"


@pytest.mark.asyncio
async def test_runtime_repairs_missing_external_evidence_contract(monkeypatch, tmp_path: Path):
    initial = make_answer(
        next_step=SupervisorNextStep.ANSWER_NOW,
        final_answer_ready=False,
        status="answered",
    ).model_copy(update={"missing_items": ["External logistics evidence"]})
    final = make_answer()

    async def fake_flow(**kwargs):
        return {"agentic_answer": initial}

    def fake_followup(**kwargs):
        assert kwargs["answer"].next_step == SupervisorNextStep.REQUEST_WEB_EVIDENCE
        return FollowUpRouteResult(
            handled=True,
            route="request_web_evidence",
            status="completed",
            message="done",
            metadata={},
        )

    async def fake_compose(context):
        return final

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)
    monkeypatch.setattr(runtime, "handle_multi_agent_follow_up_route", fake_followup)
    monkeypatch.setattr(runtime, "compose_final_answer_from_context", fake_compose)

    result = await runtime.run_process_intelligence_runtime(
        user_input="question",
        proposal_store_path=tmp_path / "proposals.json",
        web_evidence_provider=object(),
    )

    assert result.initial_answer.next_step == SupervisorNextStep.REQUEST_WEB_EVIDENCE
    assert result.runtime_status == "answered_after_followup"


@pytest.mark.asyncio
async def test_web_evidence_without_provider_returns_pending(monkeypatch, tmp_path: Path):
    initial = make_answer(
        next_step=SupervisorNextStep.REQUEST_WEB_EVIDENCE,
        final_answer_ready=False,
        status="needs_web_evidence",
    )

    async def fake_flow(**kwargs):
        return {"agentic_answer": initial}

    def fake_followup(**kwargs):
        assert kwargs["web_evidence_provider"] is None
        return FollowUpRouteResult(
            handled=True,
            route="request_web_evidence",
            status="pending",
            message="no provider",
            metadata={},
        )

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)
    monkeypatch.setattr(runtime, "handle_multi_agent_follow_up_route", fake_followup)

    result = await runtime.run_process_intelligence_runtime(
        user_input="question",
        proposal_store_path=tmp_path / "proposals.json",
    )

    assert result.runtime_status == "followup_pending"
    assert result.final_answer == initial


@pytest.mark.asyncio
async def test_store_tool_proposal_routes_without_execution(monkeypatch, tmp_path: Path):
    initial = make_answer(
        next_step=SupervisorNextStep.STORE_TOOL_PROPOSAL,
        final_answer_ready=False,
        status="needs_tool_proposal",
    )
    route_calls = []

    async def fake_flow(**kwargs):
        return {"agentic_answer": initial}

    def fake_followup(**kwargs):
        route_calls.append(kwargs)
        return FollowUpRouteResult(
            handled=True,
            route="store_tool_proposal",
            status="stored",
            message="stored",
            metadata={"proposal_id": "proposal-1"},
        )

    async def fail_compose(context):
        raise AssertionError("store_tool_proposal should not compose a new answer")

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)
    monkeypatch.setattr(runtime, "handle_multi_agent_follow_up_route", fake_followup)
    monkeypatch.setattr(runtime, "compose_final_answer_from_context", fail_compose)

    result = await runtime.run_process_intelligence_runtime(
        user_input="question",
        proposal_store_path=tmp_path / "proposals.json",
    )

    assert route_calls
    assert result.runtime_status == "answered_after_followup"
    assert result.final_answer == initial
    assert "no tool was registered or executed" in result.notes[0]
    assert result.custom_function_artifact is None
    assert result.custom_execution_result is None


@pytest.mark.asyncio
async def test_runtime_default_does_not_generate_custom_function(monkeypatch, tmp_path: Path):
    initial = make_answer(
        next_step=SupervisorNextStep.STORE_TOOL_PROPOSAL,
        final_answer_ready=False,
        status="needs_tool_proposal",
    )

    async def fake_flow(**kwargs):
        return {"agentic_answer": initial}

    def fake_followup(**kwargs):
        return FollowUpRouteResult(
            handled=True,
            route="store_tool_proposal",
            status="stored",
            message="stored",
            metadata={"proposal_id": "proposal-1"},
        )

    async def fail_generate(request):
        raise AssertionError("custom generation should be opt-in")

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)
    monkeypatch.setattr(runtime, "handle_multi_agent_follow_up_route", fake_followup)
    monkeypatch.setattr(runtime, "generate_custom_function_implementation", fail_generate)

    result = await runtime.run_process_intelligence_runtime(
        user_input="question",
        proposal_store_path=tmp_path / "proposals.json",
    )

    assert result.custom_function_artifact is None
    assert result.custom_execution_result is None


@pytest.mark.asyncio
async def test_runtime_reject_path_generates_no_custom_code(monkeypatch, tmp_path: Path):
    initial = make_answer(
        next_step=SupervisorNextStep.STORE_TOOL_PROPOSAL,
        final_answer_ready=False,
        status="needs_tool_proposal",
    )

    async def fake_flow(**kwargs):
        return {"agentic_answer": initial}

    def fake_followup(**kwargs):
        return FollowUpRouteResult(
            handled=True,
            route="store_tool_proposal",
            status="stored",
            message="stored",
            metadata={"proposal_id": "proposal-1"},
        )

    async def fail_generate(request):
        raise AssertionError("rejected custom generation should not call generator")

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)
    monkeypatch.setattr(runtime, "handle_multi_agent_follow_up_route", fake_followup)
    monkeypatch.setattr(runtime, "generate_custom_function_implementation", fail_generate)

    result = await runtime.run_process_intelligence_runtime(
        user_input="question",
        proposal_store_path=tmp_path / "proposals.json",
        allow_custom_function_generation=True,
        custom_function_generation_decision="reject",
    )

    assert result.custom_function_artifact is None
    assert "rejected" in " ".join(result.notes)


@pytest.mark.asyncio
async def test_runtime_approve_registers_and_executes_custom_function(monkeypatch, tmp_path: Path):
    proposal_store_path = tmp_path / "proposals.json"
    event_log_path = tmp_path / "event_log.csv"
    event_log_path.write_text(
        "case_id,activity,timestamp\n"
        "1,Review,2025-01-01T09:00:00\n"
        "1,Review,2025-01-01T10:00:00\n",
        encoding="utf-8",
    )
    stored = ToolProposalStore(proposal_store_path).submit_proposal(
        make_backend_proposed_analysis_tool_spec(),
        build_process_analysis_tool_registry(),
    )
    initial = make_answer(
        next_step=SupervisorNextStep.STORE_TOOL_PROPOSAL,
        final_answer_ready=False,
        status="needs_tool_proposal",
    )
    final = make_answer(status="answered")

    async def fake_flow(**kwargs):
        return {"agentic_answer": initial}

    def fake_followup(**kwargs):
        return FollowUpRouteResult(
            handled=True,
            route="store_tool_proposal",
            status="stored",
            message="stored",
            metadata={"proposal_id": stored.proposal_id},
        )

    async def fake_generate(request):
        return make_generated(proposal_id=request.proposal_id)

    async def fake_compose(context):
        assert context.event_log_evidence["evidence_type"] == "event_log"
        return final

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)
    monkeypatch.setattr(runtime, "handle_multi_agent_follow_up_route", fake_followup)
    monkeypatch.setattr(runtime, "generate_custom_function_implementation", fake_generate)
    monkeypatch.setattr(runtime, "compose_final_answer_from_context", fake_compose)

    result = await runtime.run_process_intelligence_runtime(
        user_input="question",
        proposal_store_path=proposal_store_path,
        allow_custom_function_generation=True,
        custom_function_generation_decision="approve",
        custom_function_artifact_root=tmp_path / "custom_functions",
        event_log_path=event_log_path,
    )

    activities = [event.activity for event in result.runtime_events]
    assert result.custom_function_artifact is not None
    assert result.custom_execution_result.executed_once is True
    assert result.custom_execution_result.production_executed is False
    assert result.custom_execution_result.business_action_executed is False
    assert result.custom_execution_result.evidence_type == "event_log"
    assert result.custom_execution_result.validation_status.value == "static_validation_passed"
    assert result.custom_execution_result.sandbox_status.value == "sandbox_test_passed"
    assert result.custom_execution_result.registration_status.value == "registered_readonly"
    assert result.custom_execution_result.registered_readonly is True
    assert result.final_answer == final
    assert "Custom read-only function registered" in activities
    assert "Custom read-only function execution completed" in activities
    assert "Final answer composer completed" in activities


@pytest.mark.asyncio
async def test_runtime_validation_failure_prevents_registration_and_execution(monkeypatch, tmp_path: Path):
    proposal_store_path = tmp_path / "proposals.json"
    stored = ToolProposalStore(proposal_store_path).submit_proposal(
        make_backend_proposed_analysis_tool_spec(),
        build_process_analysis_tool_registry(),
    )
    initial = make_answer(
        next_step=SupervisorNextStep.STORE_TOOL_PROPOSAL,
        final_answer_ready=False,
        status="needs_tool_proposal",
    )

    async def fake_flow(**kwargs):
        return {"agentic_answer": initial}

    def fake_followup(**kwargs):
        return FollowUpRouteResult(
            handled=True,
            route="store_tool_proposal",
            status="stored",
            message="stored",
            metadata={"proposal_id": stored.proposal_id},
        )

    async def fake_generate(request):
        return make_generated(proposal_id=request.proposal_id, generated_tests=[])

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)
    monkeypatch.setattr(runtime, "handle_multi_agent_follow_up_route", fake_followup)
    monkeypatch.setattr(runtime, "generate_custom_function_implementation", fake_generate)

    result = await runtime.run_process_intelligence_runtime(
        user_input="question",
        proposal_store_path=proposal_store_path,
        allow_custom_function_generation=True,
        custom_function_generation_decision="approve",
        custom_function_artifact_root=tmp_path / "custom_functions",
    )

    activities = [event.activity for event in result.runtime_events]
    assert result.custom_function_artifact.status.value == "static_validation_failed"
    assert result.custom_execution_result is None
    assert "Custom read-only function registered" not in activities
    assert "Custom read-only function execution completed" not in activities


@pytest.mark.asyncio
async def test_runtime_sandbox_failure_prevents_registration_and_execution(monkeypatch, tmp_path: Path):
    proposal_store_path = tmp_path / "proposals.json"
    stored = ToolProposalStore(proposal_store_path).submit_proposal(
        make_backend_proposed_analysis_tool_spec(),
        build_process_analysis_tool_registry(),
    )
    initial = make_answer(
        next_step=SupervisorNextStep.STORE_TOOL_PROPOSAL,
        final_answer_ready=False,
        status="needs_tool_proposal",
    )

    async def fake_flow(**kwargs):
        return {"agentic_answer": initial}

    def fake_followup(**kwargs):
        return FollowUpRouteResult(
            handled=True,
            route="store_tool_proposal",
            status="stored",
            message="stored",
            metadata={"proposal_id": stored.proposal_id},
        )

    async def fake_generate(request):
        return make_generated(
            proposal_id=request.proposal_id,
            generated_code="def detect_rework_loops(event_log):\n    raise ValueError('sandbox boom')\n",
        )

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)
    monkeypatch.setattr(runtime, "handle_multi_agent_follow_up_route", fake_followup)
    monkeypatch.setattr(runtime, "generate_custom_function_implementation", fake_generate)

    result = await runtime.run_process_intelligence_runtime(
        user_input="question",
        proposal_store_path=proposal_store_path,
        allow_custom_function_generation=True,
        custom_function_generation_decision="approve",
        custom_function_artifact_root=tmp_path / "custom_functions",
    )

    activities = [event.activity for event in result.runtime_events]
    assert result.custom_function_artifact.status.value == "sandbox_test_failed"
    assert result.custom_execution_result is None
    assert "Custom read-only function registered" not in activities
    assert "Custom read-only function execution completed" not in activities


@pytest.mark.asyncio
async def test_runtime_repairs_declared_tool_gap_contract(monkeypatch, tmp_path: Path):
    process_result = ProcessAnalysisResult(
        status="needs_new_tool",
        tool_gap=ToolGapAssessment(
            is_tool_gap=True,
            missing_capability="Detect rework loops.",
            why_existing_tools_are_insufficient="Existing tools do not count repeated activities.",
            proposed_tool_draft=make_process_analysis_tool_proposal_draft(),
        ),
    )
    initial = make_answer(
        next_step=SupervisorNextStep.ANSWER_NOW,
        final_answer_ready=True,
        status="answered",
    ).model_copy(
        update={"specialist_outputs": SpecialistOutputs(process_analysis=process_result)}
    )
    route_calls = []

    async def fake_flow(**kwargs):
        return {"agentic_answer": initial}

    def fake_followup(**kwargs):
        route_calls.append(kwargs)
        assert kwargs["answer"].next_step == SupervisorNextStep.STORE_TOOL_PROPOSAL
        return FollowUpRouteResult(
            handled=True,
            route="store_tool_proposal",
            status="stored",
            message="stored",
            metadata={
                "proposal_id": "proposal-1",
                "proposal_status": "proposed",
                "proposed_tool_name": "detect_rework_loops",
                "proposal_store_path": str(tmp_path / "proposals.json"),
                "executable_code_generated": False,
                "tool_registered": False,
            },
        )

    async def fail_compose(context):
        raise AssertionError("store_tool_proposal should not compose a final answer")

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)
    monkeypatch.setattr(runtime, "handle_multi_agent_follow_up_route", fake_followup)
    monkeypatch.setattr(runtime, "compose_final_answer_from_context", fail_compose)

    result = await runtime.run_process_intelligence_runtime(
        user_input="Which cases contain rework loops?",
        proposal_store_path=tmp_path / "proposals.json",
    )

    activities = [event.activity for event in result.runtime_events]
    assert route_calls
    assert result.initial_answer.next_step == SupervisorNextStep.STORE_TOOL_PROPOSAL
    assert result.initial_answer.final_answer_ready is False
    assert result.runtime_status == "answered_after_followup"
    assert "Tool proposal requested" in activities
    assert "Tool proposal stored" in activities


@pytest.mark.asyncio
async def test_missing_initial_answer_returns_failed(monkeypatch, tmp_path: Path):
    async def fake_flow(**kwargs):
        return {"status": "missing answer"}

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)

    result = await runtime.run_process_intelligence_runtime(
        user_input="question",
        proposal_store_path=tmp_path / "proposals.json",
    )

    assert result.runtime_status == "failed"
    assert "did not contain an agentic answer" in result.notes[0]
    assert "Runtime failed" in [event.activity for event in result.runtime_events]


@pytest.mark.asyncio
async def test_runtime_exports_trace_files(monkeypatch, tmp_path: Path):
    answer = make_answer()

    async def fake_flow(**kwargs):
        return {"agentic_answer": answer}

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)

    result = await runtime.run_process_intelligence_runtime(
        user_input="question",
        proposal_store_path=tmp_path / "proposals.json",
        export_trace_dir=tmp_path / "traces",
    )

    assert result.trace_id
    assert result.exported_files
    assert all(Path(path).exists() for path in result.exported_files.values())


@pytest.mark.asyncio
async def test_runtime_events_do_not_dump_raw_web_search_sources(monkeypatch, tmp_path: Path):
    initial = make_answer(
        next_step=SupervisorNextStep.REQUEST_WEB_EVIDENCE,
        final_answer_ready=False,
        status="needs_web_evidence",
    )

    async def fake_flow(**kwargs):
        return {"agentic_answer": initial}

    def fake_followup(**kwargs):
        return FollowUpRouteResult(
            handled=True,
            route="request_web_evidence",
            status="completed",
            message="done",
            metadata={
                "web_evidence_result": {
                    "request": {
                        "query": "q",
                        "objective": "o",
                        "reason_internal_evidence_is_insufficient": "r",
                    },
                    "items": [
                        {
                            "title": "A",
                            "url": "https://example.com",
                            "snippet": "snippet",
                            "proof": "proof",
                        }
                    ],
                    "provider_name": "fake",
                    "status": "completed",
                    "error": None,
                    "provider_metadata": {"web_search_sources": [{"url": "secret-ish"}]},
                }
            },
        )

    async def fake_compose(context):
        return make_answer()

    monkeypatch.setattr(runtime, "run_full_process_improvement_flow", fake_flow)
    monkeypatch.setattr(runtime, "handle_multi_agent_follow_up_route", fake_followup)
    monkeypatch.setattr(runtime, "compose_final_answer_from_context", fake_compose)

    result = await runtime.run_process_intelligence_runtime(
        user_input="question",
        proposal_store_path=tmp_path / "proposals.json",
        web_evidence_provider=object(),
    )

    event_dump = "\n".join(event.model_dump_json() for event in result.runtime_events)
    assert "web_search_sources" not in event_dump
    assert "secret-ish" not in event_dump
