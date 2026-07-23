import pytest

from agents import AgentOutputSchema

from pi_agents.multi_agent_agents import (
    action_planner_agent,
    analysis_planner_agent,
    compliance_risk_agent,
    custom_function_implementation_agent,
    final_answer_agent,
    policy_rag_agent,
    process_analysis_agent,
    supervisor_agent,
)
from orchestration.evidence_policy import EvidencePolicy
from orchestration.tool_planner import validate_agent_tool_plan
from orchestration import evidence_collector
from pi_schemas.multi_agent import (
    AnalysisPlanningResult,
    AnalysisToolRequest,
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
    planner_instructions = analysis_planner_agent.instructions.lower()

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
    assert "registered_tool_catalog" in planner_instructions
    assert "do not calculate metrics" in planner_instructions


def test_runtime_agent_definitions_are_model_compatible():
    agents = (
        analysis_planner_agent,
        process_analysis_agent,
        policy_rag_agent,
        action_planner_agent,
        compliance_risk_agent,
        supervisor_agent,
        final_answer_agent,
        custom_function_implementation_agent,
    )

    for agent in agents:
        output_schema = (
            AgentOutputSchema(agent.output_type)
            if isinstance(agent.output_type, type)
            else agent.output_type
        )
        assert output_schema.json_schema()
        assert agent.model_settings.temperature is None


def test_head_planner_accepts_only_registered_tools_and_complete_arguments():
    plan = validate_agent_tool_plan(
        "Where is approval delayed?",
        AnalysisPlanningResult(
            objective="Measure the requested delay.",
            tool_requests=[
                AnalysisToolRequest(
                    tool_name="get_transition_waiting_times",
                    purpose="Measure one direct transition.",
                    arguments={"from_activity": "Review", "to_activity": "Approve"},
                ),
                AnalysisToolRequest(
                    tool_name="invent_metric",
                    purpose="Not registered.",
                ),
                AnalysisToolRequest(
                    tool_name="find_transitions_by_keyword",
                    purpose="Missing required keyword.",
                ),
            ],
        ),
    )

    assert [step.tool_name for step in plan.steps] == ["get_transition_waiting_times"]
    assert plan.steps[0].arguments == {"from_activity": "Review", "to_activity": "Approve"}


def test_head_planner_normalizes_policy_retrieval_arguments():
    plan = validate_agent_tool_plan(
        "What does our policy say?",
        AnalysisPlanningResult(
            objective="Retrieve policy evidence.",
            tool_requests=[
                AnalysisToolRequest(
                    tool_name="retrieve_process_policy",
                    purpose="Check internal policy.",
                    arguments={"top_k": "not-a-number"},
                )
            ],
        ),
    )

    policy_step = next(step for step in plan.steps if step.tool_name == "retrieve_process_policy")
    assert policy_step.arguments == {"query": "What does our policy say?", "top_k": 3}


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
    policy = EvidencePolicy(True, False, False, False, False, "Planner selected event-log evidence.")
    plan = validate_agent_tool_plan(
        "Describe this event log",
        AnalysisPlanningResult(
            objective="Summarize the event log.",
            tool_requests=[
                AnalysisToolRequest(
                    tool_name="get_activity_statistics",
                    purpose="Summarize activity frequencies.",
                )
            ],
        ),
    )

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
