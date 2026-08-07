from __future__ import annotations

from typing import Any, Dict, List, TypedDict
from uuid import uuid4

from langgraph.graph import END, StateGraph

from orchestration.evidence_collector import collect_evidence
from orchestration.trace_logger import to_jsonable
from pi_schemas.multi_agent import AgentTraceEvent


class MultiAgentState(TypedDict, total=False):
    user_input: str
    raw_user_question: str
    conversation: List[Any]
    event_log_path: str
    documentation_path: str
    analysis_context: Dict[str, Any]
    trace_id: str
    evidence_policy: Dict[str, Any]
    tool_plan: Dict[str, Any]
    collected_evidence: Dict[str, Any]
    trace_events: List[AgentTraceEvent]


def add_trace(
    state: MultiAgentState,
    agent_name: str,
    activity: str,
    status: str,
    input_summary: str | None = None,
    output_summary: str | None = None,
    tools_used: List[str] | None = None,
    metadata: Dict[str, Any] | None = None,
) -> List[AgentTraceEvent]:
    trace_events = list(state.get("trace_events", []))
    trace_events.append(
        AgentTraceEvent(
            trace_id=state["trace_id"],
            agent_name=agent_name,
            activity=activity,
            status=status,
            input_summary=input_summary,
            output_summary=output_summary,
            tools_used=tools_used or [],
            metadata=metadata or {},
        )
    )
    return trace_events


async def collect_required_evidence_node(state: MultiAgentState) -> Dict[str, Any]:
    trace_id = state.get("trace_id") or f"trace_{uuid4().hex[:8]}"
    user_input = state["user_input"]
    event_log_path = state.get("event_log_path")
    documentation_path = state.get("documentation_path")
    policy = state.get("evidence_policy")
    tool_plan = state.get("tool_plan")
    if policy is None or tool_plan is None:
        raise ValueError("The head planner must provide evidence_policy and tool_plan.")
    collected_evidence = await collect_evidence(
        user_input=user_input,
        policy=policy,
        tool_plan=tool_plan,
        event_log_path=event_log_path,
        documentation_path=documentation_path,
    )

    policy_dict = to_jsonable(policy)
    tool_plan_dict = to_jsonable(tool_plan)
    evidence_dict = to_jsonable(collected_evidence)
    traced_state: MultiAgentState = {**state, "trace_id": trace_id}

    return {
        "trace_id": trace_id,
        "evidence_policy": policy_dict,
        "tool_plan": tool_plan_dict,
        "collected_evidence": evidence_dict,
        "trace_events": add_trace(
            traced_state,
            agent_name="supervisor",
            activity="collect_required_evidence",
            status="completed",
            input_summary=state.get("raw_user_question") or user_input,
            output_summary=(
                f"Policy={policy_dict}; Evidence keys={list(evidence_dict.keys())}"
            ),
            tools_used=[
                "collect_evidence",
            ],
        ),
    }


workflow = StateGraph(MultiAgentState)
workflow.add_node("collect_required_evidence", collect_required_evidence_node)
workflow.set_entry_point("collect_required_evidence")
workflow.add_edge("collect_required_evidence", END)

multi_agent_graph = workflow.compile()
