import pytest

from pi_agents.multi_agent_agents import (
    custom_function_implementation_agent,
    policy_rag_agent,
    process_analysis_agent,
    supervisor_agent,
)
from orchestration.evidence_policy import infer_required_evidence
from orchestration.tool_planner import create_tool_plan
from orchestration import evidence_collector
from pi_schemas.multi_agent import (
    MultiAgentDiagnosisAnswer,
    PolicyRetrievalResult,
    ProcessAnalysisResult,
    SpecialistOutputs,
    SupervisorNextStep,
    ToolGapAssessment,
    WebEvidenceRequest,
)
from tests.factories import make_process_analysis_tool_proposal_draft


def test_process_analysis_result_supports_agent_tool_proposal_draft():
    result = ProcessAnalysisResult(
        status="needs_new_tool",
        relevant_step="shipment approval",
        tool_gap=ToolGapAssessment(
            is_tool_gap=True,
            missing_capability="Detect repeated activity loops.",
            why_existing_tools_are_insufficient=(
                "Existing tools can compute waiting times but not repeated loops."
            ),
            proposed_tool_draft=make_process_analysis_tool_proposal_draft(),
        ),
    )

    assert result.status == "needs_new_tool"
    assert result.tool_gap.proposed_tool_draft is not None
    assert result.tool_gap.proposed_tool_draft.name == "detect_rework_loops"


def test_policy_retrieval_result_supports_web_evidence_request():
    result = PolicyRetrievalResult(
        status="needs_web_evidence",
        web_evidence_request=WebEvidenceRequest(
            needs_web_evidence=True,
            search_objective="Find external shipment delay best practices.",
            why_internal_evidence_is_insufficient=(
                "Internal policy only defines the SLA threshold."
            ),
            required_source_type="reputable logistics source",
        ),
    )

    assert result.status == "needs_web_evidence"
    assert result.web_evidence_request.needs_web_evidence is True
    assert "shipment delay" in result.web_evidence_request.search_objective


def test_multi_agent_answer_supports_store_tool_proposal_next_step():
    process_result = ProcessAnalysisResult(
        status="needs_new_tool",
        tool_gap=ToolGapAssessment(
            is_tool_gap=True,
            proposed_tool_draft=make_process_analysis_tool_proposal_draft(),
        ),
    )
    answer = MultiAgentDiagnosisAnswer(
        status="needs_tool_proposal",
        summary="The current registry lacks a rework-loop analysis capability.",
        confidence="medium",
        execution_trace_id="trace-123",
        next_step=SupervisorNextStep.STORE_TOOL_PROPOSAL,
        final_answer_ready=False,
        missing_items=["rework-loop analysis capability"],
        specialist_outputs=SpecialistOutputs(process_analysis=process_result),
    )

    assert answer.next_step == SupervisorNextStep.STORE_TOOL_PROPOSAL
    assert answer.specialist_outputs.process_analysis.tool_gap.proposed_tool_draft


def test_multi_agent_answer_supports_request_web_evidence_next_step():
    answer = MultiAgentDiagnosisAnswer(
        status="needs_web_evidence",
        summary="External evidence is needed.",
        confidence="low",
        execution_trace_id="trace-456",
        next_step=SupervisorNextStep.REQUEST_WEB_EVIDENCE,
        final_answer_ready=False,
        missing_items=["external shipment delay evidence"],
    )

    assert answer.next_step == SupervisorNextStep.REQUEST_WEB_EVIDENCE
    assert answer.final_answer_ready is False


def test_multi_agent_instructions_cover_follow_up_contracts():
    process_instructions = process_analysis_agent.instructions.lower()
    policy_instructions = policy_rag_agent.instructions.lower()
    supervisor_instructions = supervisor_agent.instructions.lower()
    implementation_instructions = custom_function_implementation_agent.instructions.lower()

    assert "needs_new_tool" in process_instructions
    assert "proposed_tool_draft" in process_instructions
    assert "read-only" in process_instructions
    assert "event-log evidence" in process_instructions
    assert "modify source logs" in process_instructions
    assert "rework_loops" in process_instructions
    assert "do not request a new tool" in process_instructions
    assert "activity_statistics" in process_instructions
    assert "needs_web_evidence" in policy_instructions
    assert "web_evidence_request" in policy_instructions
    assert "external" in policy_instructions
    assert "current" in policy_instructions
    assert "industry" in policy_instructions
    assert "common-cause" in policy_instructions
    assert "required_source_type" in policy_instructions
    assert "store_tool_proposal" in supervisor_instructions
    assert "rework_loops" in supervisor_instructions
    assert "activity_statistics" in supervisor_instructions
    assert "request_web_evidence" in supervisor_instructions
    assert "request_human_approval" in supervisor_instructions
    assert "approval_required" in supervisor_instructions
    assert "do not finalize" in supervisor_instructions
    assert "final_answer_ready=false" in supervisor_instructions
    assert "missing_items" in supervisor_instructions
    assert "not executed or registered" in supervisor_instructions
    assert "no real business action" in supervisor_instructions
    assert "read-only" in implementation_instructions
    assert "no file" in implementation_instructions or "read or write files" in implementation_instructions
    assert "no network" in implementation_instructions or "network access" in implementation_instructions
    assert "do not claim registration or execution" in implementation_instructions


def test_problem_question_collects_process_overview_evidence():
    policy = infer_required_evidence("Is there any problem in this log?")
    plan = create_tool_plan("Is there any problem in this log?", policy)

    assert policy.needs_event_log is True
    assert policy.needs_waiting_time is True
    assert "get_average_waiting_times" in plan.recommended_tools
    assert "get_activity_statistics" in plan.recommended_tools


def test_tool_plan_is_explicit_and_uses_registered_catalog():
    policy = infer_required_evidence("Where does rework appear?")
    plan = create_tool_plan("Where does rework appear?", policy)

    assert plan.objective
    assert plan.steps
    assert "detect_repeated_activities" in plan.registered_tool_catalog
    assert all(step.tool_name in plan.registered_tool_catalog for step in plan.steps)
    assert {step.evidence_key for step in plan.steps} >= {"case_durations", "rework_loops"}


@pytest.mark.asyncio
async def test_evidence_collector_executes_only_planned_registered_tools(monkeypatch):
    calls = []

    class FakeClient:
        def __init__(self, _url):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get_activity_statistics(self, event_log_path=None):
            calls.append(("get_activity_statistics", event_log_path))
            return [{"activity": "Review", "count": 2}]

    monkeypatch.setattr(evidence_collector, "ProcessMiningMCPClient", FakeClient)
    policy = infer_required_evidence("Describe this event log")
    plan = create_tool_plan("Describe this event log", policy)

    result = await evidence_collector.collect_evidence(
        "Describe this event log",
        policy,
        plan,
        event_log_path="selected.csv",
    )

    assert calls == [("get_activity_statistics", "selected.csv")]
    assert result["activity_statistics"][0]["activity"] == "Review"
    assert result["tool_calls"] == [
        {
            "tool_name": "get_activity_statistics",
            "status": "succeeded",
            "evidence_key": "activity_statistics",
        }
    ]
