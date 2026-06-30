import os
import pytest
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from orchestration.multi_agent_graph import multi_agent_graph


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_MCP_INTEGRATION") != "1",
    reason="requires local MCP server; run with RUN_MCP_INTEGRATION=1",
)


@pytest.mark.asyncio
async def test_stage8_multi_agent_graph_shipment_delay_action_question():
    final_state = await multi_agent_graph.ainvoke(
        {
            "user_input": "The shipment step seems delayed. What should I check, and can I trigger a follow-up action?",
            "conversation": [],
        }
    )

    assert "process_analysis" in final_state
    assert "policy_retrieval" in final_state
    assert "action_proposal" in final_state
    assert "risk_assessment" in final_state
    assert "final_answer" in final_state
    assert "trace_events" in final_state
    assert "evidence_policy" in final_state
    assert "tool_plan" in final_state
    assert "collected_evidence" in final_state
    assert "stage7_state" not in final_state

    process_analysis = final_state["process_analysis"]
    policy_retrieval = final_state["policy_retrieval"]
    action_proposal = final_state["action_proposal"]
    risk_assessment = final_state["risk_assessment"]
    final_answer = final_state["final_answer"]
    trace_events = final_state["trace_events"]

    assert process_analysis.status in ["completed", "insufficient_evidence"]
    assert policy_retrieval.status in ["completed", "no_relevant_policy_found"]

    assert action_proposal.action_type == "create_follow_up_task"
    assert action_proposal.execution_mode == "requires_human_approval"

    assert risk_assessment.human_approval_required is True
    assert risk_assessment.audit_log_required is True

    assert final_answer.status == "answered"
    assert final_answer.proposed_action.action_type == "create_follow_up_task"
    assert final_answer.risk_assessment.human_approval_required is True

    agent_names = [event.agent_name for event in trace_events]

    assert "supervisor" in agent_names
    assert "process_analyst_agent" in agent_names
    assert "policy_rag_agent" in agent_names
    assert "action_planner_agent" in agent_names
    assert "compliance_risk_agent" in agent_names
    assert "supervisor_agent" in agent_names
