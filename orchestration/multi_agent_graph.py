from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, TypedDict
from uuid import uuid4

from langgraph.graph import StateGraph, END

from pi_schemas.common import EvidenceItem
from pi_schemas.multi_agent import (
    ActionProposal,
    AgentTraceEvent,
    MultiAgentDiagnosisAnswer,
    PolicyRetrievalResult,
    ProcessAnalysisResult,
    RiskAssessment
)

from orchestration.evidence_policy import infer_required_evidence
from orchestration.tool_planner import create_tool_plan
from orchestration.evidence_collector import collect_evidence

class MultiAgentState(TypedDict, total=False):
    user_input: str
    conversation: List[Any]
    event_log_path: str

    trace_id: str

    evidence_policy: Dict[str, Any]
    tool_plan: Dict[str, Any]
    collected_evidence: Dict[str, Any]

    process_analysis: ProcessAnalysisResult
    policy_retrieval: PolicyRetrievalResult
    action_proposal: ActionProposal
    risk_assessment: RiskAssessment

    trace_events: List[AgentTraceEvent]
    final_answer: MultiAgentDiagnosisAnswer

def to_dict(obj: Any) -> Any:
    if obj is None:
        return {}

    if isinstance(obj, dict):
        return {key: to_dict(value) for key, value in obj.items()}
    
    if isinstance(obj, list):
        return [to_dict(item) for item in obj]
    
    if hasattr(obj, "model_dump"):
        return to_dict(obj.model_dump())
    
    if hasattr(obj, "dict"):
        return to_dict(obj.dict())
    
    if hasattr(obj, "__dict__"):
        return {
            key: to_dict(value)
            for key, value in vars(obj).items()
            if not key.startswith("_")
        }
    
    return obj

def add_trace(state: MultiAgentState, agent_name: str, activity: str, status: str, input_summary: Optional[str] = None, output_summary: Optional[str] = None, tools_used: Optional[List[str]] = None, metadata: Optional[Dict[str, Any]] = None) -> List[AgentTraceEvent]:
    trace_events = list(state.get("trace_events", []))

    trace_events.append(
        AgentTraceEvent(
            trace_id = state["trace_id"],
            agent_name = agent_name,
            activity = activity,
            status = status,
            input_summary = input_summary,
            output_summary = output_summary,
            tools_used = tools_used or [],
            metadata = metadata or {}
        )
    )

    return trace_events

def stringify(value: Any, max_chars: int = 500) -> str:
    text = json.dumps(to_dict(value), ensure_ascii=False, default=str)
    if len(text) > max_chars:
        return text[:max_chars] + "..."
    return text

def extract_transition_name(item: Any) -> Optional[str]:
    item = to_dict(item)

    if isinstance(item, str):
        return item
    
    if not isinstance(item, dict):
        return None
    
    if "transition" in item:
        return str(item["transition"])
    
    from_activity = (
        item.get("from_activity")
        or item.get("source_activity")
        or item.get("from")
    )
    to_activity = (
        item.get("to_activity")
        or item.get("target_activity")
        or item.get("to")
    )

    if from_activity and to_activity:
        return f"{from_activity} -> {to_activity}"
    
    if "name" in item:
        return str(item["name"])
    
    return None

def extract_waiting_time_value(item: Any) -> Optional[float]:
    item = to_dict(item)

    if isinstance(item, (int, float)):
        return float(item)
    
    if not isinstance(item, dict):
        return None
    
    candidate_keys = [
        "average_waiting_time_hours",
        "avg_waiting_time_hours",
        "waiting_time_hours",
        "average_waiting_time",
        "avg_waiting_time",
        "duration_hours",
        "value"
    ]

    for key in candidate_keys:
        value = item.get(key)
        if isinstance(value, (int, float)):
            return float(value)
    
    return None

def summarize_average_waiting_times(average_waiting_time: Any) -> tuple[Optional[str], str]:
    data = to_dict(average_waiting_time)

    if not data:
        return None, "No average waiting-time evidence was found."
    
    if isinstance(data, dict):
        numeric_items = {
            str(key): value
            for key, value in data.items()
            if isinstance(value, (int, float))
        }

        if numeric_items:
            bottleneck = max(numeric_items, key=numeric_items.get)
            value = numeric_items[bottleneck]
            return bottleneck, f"The largest average waiting time is {bottleneck}: {value}."
        
        return None, stringify(data)
    
    if isinstance(data, list):
        best_item = None
        best_value = None

        for item in data:
            value = extract_waiting_time_value(item)
            if value is not None and (best_value is None or value > best_value):
                best_item = item
                best_value = value
        
        if best_item is not None:
            transition = extract_transition_name(best_item) or "unknown transition"
            return (
                transition, f"The largest average waiting time appears to be {transition}: {best_value}."
            )
        
        return None, stringify(data)
    
    return None, str(data)


def summarize_rework_loops(rework_loops: Any) -> str | None:
    data = to_dict(rework_loops)
    if not data:
        return None
    if isinstance(data, list):
        case_count = len(data)
        top = data[0] if data else {}
        repeated = top.get("repeated_activities", []) if isinstance(top, dict) else []
        if repeated:
            activity = repeated[0].get("activity")
            count = repeated[0].get("count")
            algorithm = top.get("algorithm", "rework detection")
            return (
                f"Using {algorithm}, detected repeated activities in {case_count} cases; "
                f"top repeated activity example is {activity} ({count} occurrences in one case)."
            )
        return f"Detected repeated activities in {case_count} cases."
    return stringify(data)


def summarize_activity_statistics(activity_statistics: Any) -> str | None:
    data = to_dict(activity_statistics)
    if not isinstance(data, list) or not data:
        return None
    top = data[:5]
    event_count = sum(item.get("count", 0) for item in data if isinstance(item, dict))
    activity_count = len(data)
    top_text = ", ".join(
        f"{item.get('activity')} ({item.get('count')})"
        for item in top
        if isinstance(item, dict)
    )
    return (
        f"This event log contains {event_count} events across {activity_count} activities. "
        f"The most frequent activities are: {top_text}."
    )

async def collect_required_evidence_node(state: MultiAgentState) -> Dict[str, Any]:
    trace_id = state.get("trace_id") or f"trace_{uuid4().hex[:8]}"
    user_input = state["user_input"]
    event_log_path = state.get("event_log_path")

    policy = infer_required_evidence(user_input)
    tool_plan = create_tool_plan(user_input, policy)
    collected_evidence = await collect_evidence(
        user_input=user_input,
        policy=policy,
        tool_plan=tool_plan,
        event_log_path=event_log_path,
    )
    
    policy_dict = to_dict(policy)
    tool_plan_dict = to_dict(tool_plan)
    collected_evidence_dict = to_dict(collected_evidence)

    new_state: MultiAgentState = {
        **state,
        "trace_id": trace_id,
        "evidence_policy": policy_dict,
        "tool_plan": tool_plan_dict,
        "collected_evidence": collected_evidence_dict
    }

    return {
        "trace_id": trace_id,
        "evidence_policy": policy_dict,
        "tool_plan": tool_plan_dict,
        "collected_evidence": collected_evidence_dict,
        "trace_events": add_trace(
            new_state,
            agent_name="supervisor",
            activity="collect_required_evidence",
            status = "completed",
            input_summary=user_input,
            output_summary=(
                f"Policy={policy_dict}; "
                f"Evidence keys={list(collected_evidence_dict.keys())}"
            ),
            tools_used=["infer_evidence_policy", "create_tool_plan", "collect_evidence"]
        )
    }

async def process_analyst_node(state: MultiAgentState) -> Dict[str, Any]:
    evidence = to_dict(state.get("collected_evidence", {}))

    average_waiting_times = evidence.get("average_waiting_times")
    transition, summary = summarize_average_waiting_times(average_waiting_times)
    activity_summary = summarize_activity_statistics(evidence.get("activity_statistics"))
    rework_summary = summarize_rework_loops(evidence.get("rework_loops"))

    case_outliers_raw = (
        evidence.get("case_durations")
        or evidence.get("slow_cases")
        or evidence.get("per_case_transition_waiting_times")
        or []
    )

    process_evidence = []

    if average_waiting_times:
        process_evidence.append(
            EvidenceItem(
                source_type="event_log",
                source_name="collected_evidence.average_waiting_times",
                metric="average_waiting_times",
                value=stringify(average_waiting_times),
                interpretation=summary
            )
        )

    if activity_summary:
        process_evidence.append(
            EvidenceItem(
                source_type="event_log",
                source_name="collected_evidence.activity_statistics",
                metric="activity_statistics",
                value=stringify(evidence.get("activity_statistics")),
                interpretation=activity_summary,
            )
        )

    if rework_summary:
        process_evidence.append(
            EvidenceItem(
                source_type="event_log",
                source_name="collected_evidence.rework_loops",
                metric="rework_loops",
                value=stringify(evidence.get("rework_loops")),
                interpretation=rework_summary,
            )
        )
    
    status = "completed" if process_evidence else "insufficient_evidence"

    result = ProcessAnalysisResult(
        status=status,
        relevant_step="shipment" if "shipment" in state["user_input"].lower() else None,
        bottleneck_transition=transition,
        waiting_time_summary=rework_summary or activity_summary or summary,
        case_outliers = [stringify(case_outliers_raw)] if case_outliers_raw else [],
        evidence = process_evidence,
        confidence = "medium" if process_evidence else "low",
        notes= "This node only reports event-log/process evidence."
    )

    return {
        "process_analysis": result,
        "trace_events": add_trace(
            state,
            agent_name="process_analyst_agent",
            activity="analyze_process_evidence",
            status="completed",
            input_summary=state["user_input"],
            output_summary=result.waiting_time_summary,
            tools_used=["average_waiting_times_from_collected_evidence", "rework_loops_from_collected_evidence"]
        )
    }

async def policy_rag_node(state: MultiAgentState) -> Dict[str, Any]:
    evidence = to_dict(state.get("collected_evidence", {}))

    docs = (
        evidence.get("documentation_evidence")
        or evidence.get("process_documentation")
        or evidence.get("retrieved_documents")
        or []
    )

    policy_evidence = []

    if docs:
        policy_evidence.append(
            EvidenceItem(
                source_type="process_documentation",
                source_name="collected_evidence.documentation_evidence",
                metric="retrieved_policy",
                value=stringify(docs),
                interpretation="Relevant process documentation was retrieved for the user question."
            )
        )

    docs_text = stringify(docs).lower()

    sla_threshold = None
    if "24" in docs_text and "48" in docs_text:
        sla_threshold = "24-48 hours"

    elif "24" in docs_text:
        sla_threshold = "24 hours"

    result = PolicyRetrievalResult(
        status = "completed" if policy_evidence else "no_relevant_policy_found",
        relevant_policy="Shipment Preparation" if "shipment" in docs_text else None,
        sla_threshold=sla_threshold,
        delay_causes=[],
        evidence=policy_evidence,
        confidence="medium" if policy_evidence else "low",
        notes = "This node only reports documentation/SLA/policy evidence."
    )

    return {
        "policy_retrieval": result,
        "trace_events": add_trace(
            state,
            agent_name="policy_rag_agent",
            activity="retrieve_policy_evidence",
            status="completed",
            input_summary=state["user_input"],
            output_summary=result.relevant_policy or result.status,
            tools_used=["documentation_evidence_from_collected_evidence"]
        )
    }

async def action_planner_node(state: MultiAgentState) -> Dict[str, Any]:
    user_input = state["user_input"].lower()

    wants_action = any(
        keyword in user_input
        for keyword in ["action", "trigger", "follow-up", "follow up", "notify", "task", "perform", "execute"]
    )

    if wants_action:
        action = ActionProposal(
            action_type="create_follow_up_task",
            action_description=(
                "Create a follow-up task for the responsible operations or warehouse team "
                "to check delayed shipment cases before any automated execution."
            ),
            target_object="shipment",
            required_inputs=["case_id", "order_id", "current_shipment_status"],
            execution_mode="requires_human_approval",
            reason=(
                "The user asked whether a follow-up action can be triggered, but the MVP "
                "should only propose the action and require approval."
            ),
        )
    else:
        action = ActionProposal(
            action_type="no_action",
            action_description="No operational action was requested.",
            target_object = None,
            required_inputs=[],
            execution_mode="proposal_only",
            reason = "The user did not ask to trigger or prepare an action."
        )
    
    return {
        "action_proposal": action,
        "trace_events": add_trace(
            state,
            agent_name="action_planner_agent",
            activity="propose_action",
            status="completed",
            input_summary=state["user_input"],
            output_summary=action.action_type,
            tools_used=[]
        )
    }

async def risk_assessment_node(state: MultiAgentState) -> Dict[str, Any]:
    action = state["action_proposal"]

    if action.action_type == "no_action":
        risk = RiskAssessment(
            personal_data_involved=False,
            customer_or_order_data_exposed=False,
            permission_required=False,
            human_approval_required=False,
            audit_log_required=True,
            risk_level="low",
            risk_flags=["audit_log_recommended"],
            reason="No operational action is proposed, but the diagnostic trace should still be logged.",
        )
    else:
        risk = RiskAssessment(
            personal_data_involved=False,
            customer_or_order_data_exposed=True,
            permission_required=True,
            human_approval_required=True,
            audit_log_required=True,
            risk_level="medium",
            risk_flags=[
                "order_data_exposed",
                "permission_required",
                "human_approval_required",
                "audit_log_required",
            ],
            reason=(
                "The proposed follow-up task may expose order or shipment-level data. "
                "Human approval and audit logging are required before execution."
            ),
        )

    return {
        "risk_assessment": risk,
        "trace_events": add_trace(
            state,
            agent_name="compliance_risk_agent",
            activity="assess_action_risk",
            status="completed",
            input_summary=action.action_type,
            output_summary=f"risk_level={risk.risk_level}, approval={risk.human_approval_required}",
            tools_used=[],
        ),
    }


async def supervisor_aggregate_node(state: MultiAgentState) -> Dict[str, Any]:
    process = state.get("process_analysis")
    policy = state.get("policy_retrieval")
    action = state.get("action_proposal")
    risk = state.get("risk_assessment")

    process_finding = (
        process.waiting_time_summary
        if process
        else "No process analysis result was produced."
    )

    policy_finding = (
        f"Relevant policy: {policy.relevant_policy}; SLA threshold: {policy.sla_threshold}"
        if policy and policy.status == "completed"
        else "No relevant policy evidence was found."
    )

    if risk and risk.human_approval_required:
        status = "answered"
        recommended_next_check = (
            "Review the delayed shipment cases, confirm the responsible team, "
            "and approve the follow-up task before execution."
        )
    else:
        status = "answered"
        recommended_next_check = "Review the process evidence before deciding on follow-up action."

    final_answer = MultiAgentDiagnosisAnswer(
        status=status,
        summary=(
            "The shipment delay question was handled through separated process, policy, "
            "action-planning, and risk-assessment nodes."
        ),
        process_finding=process_finding,
        policy_finding=policy_finding,
        proposed_action=action,
        risk_assessment=risk,
        recommended_next_check=recommended_next_check,
        confidence="medium",
        execution_trace_id=state["trace_id"],
    )

    return {
        "final_answer": final_answer,
        "trace_events": add_trace(
            state,
            agent_name="supervisor_agent",
            activity="aggregate_specialist_outputs",
            status="completed",
            input_summary=state["user_input"],
            output_summary=final_answer.summary,
            tools_used=[],
        ),
    }


workflow = StateGraph(MultiAgentState)

workflow.add_node("collect_required_evidence", collect_required_evidence_node)
workflow.add_node("process_analyst", process_analyst_node)
workflow.add_node("policy_rag", policy_rag_node)
workflow.add_node("action_planner", action_planner_node)
workflow.add_node("risk_assessment", risk_assessment_node)
workflow.add_node("supervisor_aggregate", supervisor_aggregate_node)

workflow.set_entry_point("collect_required_evidence")

workflow.add_edge("collect_required_evidence", "process_analyst")
workflow.add_edge("process_analyst", "policy_rag")
workflow.add_edge("policy_rag", "action_planner")
workflow.add_edge("action_planner", "risk_assessment")
workflow.add_edge("risk_assessment", "supervisor_aggregate")
workflow.add_edge("supervisor_aggregate", END)

multi_agent_graph = workflow.compile()
