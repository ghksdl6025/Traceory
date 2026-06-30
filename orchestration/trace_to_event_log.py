from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


DEFAULT_TRACE_PATH = Path("logs") / "multi_agent_traces.jsonl"
DEFAULT_EVENT_LOG_PATH = Path("logs") / "multi_agent_event_log.csv"
APPROVAL_LOG_PATH = Path("logs") / "action_approvals.jsonl"
EXECUTION_LOG_PATH = Path("logs") / "simulated_action_executions.jsonl"
ENTRYPOINT_TRACE_PATH = Path("logs") / "process_improvement_entrypoint_runs.jsonl"
UNIFIED_EVENT_LOG_PATH = Path("logs") / "process_improvement_event_log.csv"

EVENT_LOG_FIELDS = [
    "case_id",
    "activity",
    "timestamp",
    "resource",
    "lifecycle",
    "status",
    "event_index",

    "route",
    "selected_specialist",
    "main_trace_id",

    "tools_used",
    "input_summary",
    "output_summary",
    "user_input",

    "final_status",
    "action_type",
    "target_object",
    "execution_mode",
    "risk_level",
    "human_approval_required",
    "audit_log_required",
    "real_execution_performed",
]


# Shared helpers


def read_jsonl(path: Path) -> Iterable[Dict[str, Any]]:
    """Read a JSONL file into dictionaries; missing files behave like empty logs."""
    if not path.exists():
        return []

    records = []

    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))

    return records


def parse_timestamp(value: Optional[str]) -> datetime:
    """Parse an ISO timestamp, falling back to current UTC time for old/empty records."""
    if not value:
        return datetime.utcnow()

    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return datetime.utcnow()


def stringify_tools(tools: Any) -> str:
    """Format a tool list for one CSV cell."""
    if not tools:
        return ""

    if isinstance(tools, list):
        return ";".join(str(tool) for tool in tools)

    return str(tools)


def sort_event_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return sorted(
        rows,
        key=lambda row: (
            row.get("case_id", ""),
            int(row.get("event_index", 0)),
            row.get("timestamp", ""),
        ),
    )


def write_event_log(rows: List[Dict[str, Any]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=EVENT_LOG_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


# Legacy multi-agent trace conversion


def get_final_answer_fields(record: Dict[str, Any]) -> Dict[str, Any]:
    final_answer = record.get("final_answer") or {}

    proposed_action = final_answer.get("proposed_action") or {}
    risk_assessment = final_answer.get("risk_assessment") or {}

    return {
        "final_status": final_answer.get("status", ""),
        "action_type": proposed_action.get("action_type", ""),
        "target_object": proposed_action.get("target_object", ""),
        "execution_mode": proposed_action.get("execution_mode", ""),
        "risk_level": risk_assessment.get("risk_level", ""),
        "human_approval_required": risk_assessment.get("human_approval_required", ""),
        "audit_log_required": risk_assessment.get("audit_log_required", ""),
    }


def trace_record_to_event_rows(record: Dict[str, Any]) -> List[Dict[str, Any]]:
    trace_id = record.get("trace_id", "")
    user_input = record.get("user_input", "")
    base_timestamp = parse_timestamp(record.get("timestamp"))

    final_fields = get_final_answer_fields(record)

    trace_events = record.get("deterministic_trace_events") or []

    rows: List[Dict[str, Any]] = []

    for index, event in enumerate(trace_events):
        event_timestamp = event.get("timestamp")
        
        if event_timestamp:
            timestamp = parse_timestamp(event_timestamp)
        else:
            timestamp = base_timestamp + timedelta(seconds=index)

        rows.append(
            {
                "case_id": trace_id,
                "activity": event.get("activity", ""),
                "timestamp": timestamp.isoformat(),
                "resource": event.get("agent_name", ""),
                "lifecycle": "complete",
                "status": event.get("status", ""),
                "event_index": index,
                "tools_used": stringify_tools(event.get("tools_used", [])),
                "input_summary": event.get("input_summary", ""),
                "output_summary": event.get("output_summary", ""),
                "user_input": user_input,
                **final_fields,
            }
        )

    # Add one final event for the agentic supervisor output.
    final_timestamp = parse_timestamp(record.get("timestamp"))

    if rows:
        latest_trace_timestamp = max(parse_timestamp(row["timestamp"]) for row in rows if row.get("timestamp"))
        
        if final_timestamp <=latest_trace_timestamp:
            final_timestamp = latest_trace_timestamp + timedelta(milliseconds=1)
            
    rows.append(
        {
            "case_id": trace_id,
            "activity": "produce_agentic_supervisor_answer",
            "timestamp": final_timestamp.isoformat(),
            "resource": "supervisor_agent",
            "lifecycle": "complete",
            "status": final_fields["final_status"],
            "event_index": len(rows),
            "tools_used": "agents_as_tools",
            "input_summary": "specialist outputs and collected evidence",
            "output_summary": (record.get("final_answer") or {}).get("summary", ""),
            "user_input": user_input,
            **final_fields,
        }
    )

    return rows


def convert_traces_to_event_log(
    trace_path: Path = DEFAULT_TRACE_PATH,
    output_path: Path = DEFAULT_EVENT_LOG_PATH,
) -> List[Dict[str, Any]]:
    """Convert legacy multi-agent trace logs into the legacy event-log CSV."""
    records = read_jsonl(trace_path)

    rows: List[Dict[str, Any]] = []

    for record in records:
        rows.extend(trace_record_to_event_rows(record))
    rows.extend(approval_records_to_event_rows())
    rows.extend(execution_records_to_event_rows())

    rows = sort_event_rows(rows)
    write_event_log(rows, output_path)

    return rows


# Approval/execution rows used by the legacy converter

def approval_records_to_event_rows(approval_path: Path = APPROVAL_LOG_PATH) -> List[Dict[str, Any]]:
    if not approval_path.exists():
        return []
    
    rows = []

    for record in read_jsonl(approval_path):
        event_type = record.get("event_type", "")
        timestamp = record.get("timestamp", "")
        approval = record.get("approval") or {}
        
        trace_id = approval.get("trace_id", "")
        approval_id = approval.get("approval_id", "")
        action = approval.get("action") or {}
        risk = approval.get("risk_assessment") or {}

        if event_type == "approval_requested":
            activity = "create_approval_request"
            resource = "approval_mcp_tool"
            status = approval.get("status", "pending")
        elif event_type == "approval_decided":
            status = approval.get("status", "")
            activity = f"record_approval_decision_{status}"
            resource = "human_user"
        else:
            activity = event_type
            resource = "approval_mcp_tool"
            status = approval.get("status", "")

        rows.append(
            {
                "case_id": trace_id,
                "activity": activity,
                "timestamp": timestamp,
                "resource": resource,
                "lifecycle": "complete",
                "status": status,
                "event_index": 1000 + len(rows),
                "tools_used": "mcp_approval_tool",
                "input_summary": approval_id,
                "output_summary": approval.get("decision_reason", ""),
                "user_input": approval.get("user_input", ""),
                "final_status": "",
                "action_type": action.get("action_type", ""),
                "target_object": action.get("target_object", ""),
                "execution_mode": action.get("execution_mode", ""),
                "risk_level": risk.get("risk_level", ""),
                "human_approval_required": risk.get("human_approval_required", ""),
                "audit_log_required": risk.get("audit_log_required", ""),
            }
        )

    return rows

def execution_records_to_event_rows(
    execution_path: Path = EXECUTION_LOG_PATH,
) -> List[Dict[str, Any]]:
    if not execution_path.exists():
        return []

    rows = []

    for record in read_jsonl(execution_path):
        event_type = record.get("event_type", "")
        timestamp = record.get("timestamp", "")
        execution = record.get("result") or {}

        trace_id = execution.get("trace_id", "")

        rows.append(
            {
                "case_id": trace_id,
                "activity": f"simulate_action_execution_{execution.get('status', '')}",
                "timestamp": timestamp,
                "resource": "execution_mcp_tool",
                "lifecycle": "complete",
                "status": execution.get("status", ""),
                "event_index": 2000 + len(rows),
                "tools_used": "mcp_simulated_execution_tool",
                "input_summary": execution.get("approval_id", ""),
                "output_summary": execution.get("message", ""),
                "user_input": "",
                "final_status": execution.get("status", ""),
                "action_type": execution.get("action_type", ""),
                "target_object": execution.get("target_object", ""),
                "execution_mode": "simulation_only",
                "risk_level": "",
                "human_approval_required": "",
                "audit_log_required": "",
            }
        )

    return rows

# Current unified process-improvement entrypoint conversion


def add_entrypoint_row(
    rows: List[Dict[str, Any]],
    *,
    case_id: str,
    activity: str,
    timestamp: datetime,
    resource: str,
    status: str,
    event_index: int,
    route: str,
    selected_specialist: str,
    user_input: str,
    tools_used: Any = "",
    input_summary: str = "",
    output_summary: str = "",
    main_trace_id: str = "",
    final_status: str = "",
    action_type: str = "",
    target_object: str = "",
    execution_mode: str = "",
    risk_level: str = "",
    human_approval_required: Any = "",
    audit_log_required: Any = "",
    real_execution_performed: Any = "",
) -> None:
    rows.append(
        {
            "case_id": case_id,
            "activity": activity,
            "timestamp": timestamp.isoformat(),
            "resource": resource,
            "lifecycle": "complete",
            "status": status,
            "event_index": event_index,
            "route": route,
            "selected_specialist": selected_specialist,
            "tools_used": stringify_tools(tools_used),
            "input_summary": input_summary,
            "output_summary": output_summary,
            "user_input": user_input,
            "main_trace_id": main_trace_id,
            "final_status": final_status,
            "action_type": action_type,
            "target_object": target_object,
            "execution_mode": execution_mode,
            "risk_level": risk_level,
            "human_approval_required": human_approval_required,
            "audit_log_required": audit_log_required,
            "real_execution_performed": real_execution_performed,
        }
    )


def entrypoint_record_to_event_rows(record: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Convert one current entrypoint JSONL record into unified event-log rows."""
    rows: List[Dict[str, Any]] = []

    case_id = record.get("entry_trace_id", "")
    user_input = record.get("user_input", "")

    route_decision = record.get("route_decision") or {}
    routed_result = record.get("routed_result") or record.get("result") or {}

    route = route_decision.get("route", "")
    selected_specialist = route_decision.get("specialist_type") or ""

    started_at = parse_timestamp(record.get("started_at"))
    route_decided_at = parse_timestamp(record.get("route_decided_at"))
    route_execution_started_at = parse_timestamp(record.get("route_execution_started_at"))
    completed_at = parse_timestamp(record.get("completed_at"))

    add_entrypoint_row(
        rows,
        case_id=case_id,
        activity="receive_user_question",
        timestamp=started_at,
        resource="user",
        status="received",
        event_index=0,
        route=route,
        selected_specialist=selected_specialist,
        user_input=user_input,
        input_summary=user_input,
    )

    add_entrypoint_row(
        rows,
        case_id=case_id,
        activity="route_question",
        timestamp=route_decided_at,
        resource="entry_router_agent",
        status=route,
        event_index=1,
        route=route,
        selected_specialist=selected_specialist,
        user_input=user_input,
        input_summary=user_input,
        output_summary=route_decision.get("reason", ""),
        tools_used="entry_router_agent",
    )

    if route == "specialist_handoff":
        answer = routed_result.get("answer") or {}
        answer_status = answer.get("status", "")

        add_entrypoint_row(
            rows,
            case_id=case_id,
            activity=f"dispatch_to_specialist_{selected_specialist}",
            timestamp=route_execution_started_at,
            resource="process_improvement_entrypoint",
            status="dispatched",
            event_index=2,
            route=route,
            selected_specialist=selected_specialist,
            user_input=user_input,
            input_summary=user_input,
            output_summary=f"selected_specialist={selected_specialist}",
        )

        add_entrypoint_row(
            rows,
            case_id=case_id,
            activity=f"produce_specialist_answer_{answer_status}",
            timestamp=completed_at,
            resource=f"{selected_specialist}_specialist_agent",
            status=answer_status,
            event_index=3,
            route=route,
            selected_specialist=selected_specialist,
            user_input=user_input,
            input_summary=user_input,
            output_summary=answer.get("summary", ""),
            final_status=answer_status,
        )

        return rows

    if route == "main_process_improvement":
        main_trace_id = routed_result.get("trace_id", "")

        add_entrypoint_row(
            rows,
            case_id=case_id,
            activity="dispatch_to_main_process_improvement",
            timestamp=route_execution_started_at,
            resource="process_improvement_entrypoint",
            status="dispatched",
            event_index=2,
            route=route,
            selected_specialist=selected_specialist,
            user_input=user_input,
            input_summary=user_input,
            output_summary=f"main_trace_id={main_trace_id}",
            main_trace_id=main_trace_id,
        )

        deterministic_state = routed_result.get("deterministic_state") or {}
        trace_events = deterministic_state.get("trace_events") or []

        event_index = 3

        for event in trace_events:
            add_entrypoint_row(
                rows,
                case_id=case_id,
                activity=event.get("activity", ""),
                timestamp=parse_timestamp(event.get("timestamp")),
                resource=event.get("agent_name", ""),
                status=event.get("status", ""),
                event_index=event_index,
                route=route,
                selected_specialist=selected_specialist,
                user_input=user_input,
                tools_used=event.get("tools_used", []),
                input_summary=event.get("input_summary", ""),
                output_summary=event.get("output_summary", ""),
                main_trace_id=main_trace_id,
            )
            event_index += 1

        answer = routed_result.get("agentic_answer") or {}
        proposed_action = answer.get("proposed_action") or {}
        risk = answer.get("risk_assessment") or {}

        add_entrypoint_row(
            rows,
            case_id=case_id,
            activity="produce_agentic_supervisor_answer",
            timestamp=parse_timestamp(
                routed_result.get("agentic_answer_produced_at")
                or routed_result.get("completed_at")
                or record.get("completed_at")
            ),
            resource="supervisor_agent",
            status=answer.get("status", "answered"),
            event_index=event_index,
            route=route,
            selected_specialist=selected_specialist,
            user_input=user_input,
            tools_used="agents_as_tools",
            input_summary="specialist outputs and collected evidence",
            output_summary=answer.get("summary", ""),
            main_trace_id=main_trace_id,
            final_status=answer.get("status", ""),
            action_type=proposed_action.get("action_type", ""),
            target_object=proposed_action.get("target_object", ""),
            execution_mode=proposed_action.get("execution_mode", ""),
            risk_level=risk.get("risk_level", ""),
            human_approval_required=risk.get("human_approval_required", ""),
            audit_log_required=risk.get("audit_log_required", ""),
        )
        event_index += 1

        approval_request = routed_result.get("approval_request")
        if approval_request:
            action = approval_request.get("action") or {}
            approval_risk = approval_request.get("risk_assessment") or {}

            add_entrypoint_row(
                rows,
                case_id=case_id,
                activity="create_approval_request",
                timestamp=parse_timestamp(approval_request.get("created_at")),
                resource="approval_mcp_tool",
                status=approval_request.get("status", "pending"),
                event_index=event_index,
                route=route,
                selected_specialist=selected_specialist,
                user_input=user_input,
                tools_used="mcp_approval_tool",
                input_summary=approval_request.get("approval_id", ""),
                output_summary=approval_request.get("status", ""),
                main_trace_id=main_trace_id,
                action_type=action.get("action_type", ""),
                target_object=action.get("target_object", ""),
                execution_mode=action.get("execution_mode", ""),
                risk_level=approval_risk.get("risk_level", ""),
                human_approval_required=approval_risk.get("human_approval_required", ""),
                audit_log_required=approval_risk.get("audit_log_required", ""),
            )
            event_index += 1

        approval_decision = routed_result.get("approval_decision")
        if approval_decision:
            action = approval_decision.get("action") or {}
            approval_risk = approval_decision.get("risk_assessment") or {}
            decision_status = approval_decision.get("status", "")

            add_entrypoint_row(
                rows,
                case_id=case_id,
                activity=f"record_approval_decision_{decision_status}",
                timestamp=parse_timestamp(approval_decision.get("decided_at")),
                resource="human_user",
                status=decision_status,
                event_index=event_index,
                route=route,
                selected_specialist=selected_specialist,
                user_input=user_input,
                tools_used="mcp_approval_tool",
                input_summary=approval_decision.get("approval_id", ""),
                output_summary=approval_decision.get("decision_reason", ""),
                main_trace_id=main_trace_id,
                action_type=action.get("action_type", ""),
                target_object=action.get("target_object", ""),
                execution_mode=action.get("execution_mode", ""),
                risk_level=approval_risk.get("risk_level", ""),
                human_approval_required=approval_risk.get("human_approval_required", ""),
                audit_log_required=approval_risk.get("audit_log_required", ""),
            )
            event_index += 1

        execution_result = routed_result.get("execution_result")
        if execution_result:
            execution_status = execution_result.get("status", "")

            add_entrypoint_row(
                rows,
                case_id=case_id,
                activity=f"simulate_action_execution_{execution_status}",
                timestamp=parse_timestamp(execution_result.get("executed_at")),
                resource="execution_mcp_tool",
                status=execution_status,
                event_index=event_index,
                route=route,
                selected_specialist=selected_specialist,
                user_input=user_input,
                tools_used="mcp_simulated_execution_tool",
                input_summary=execution_result.get("approval_id", ""),
                output_summary=execution_result.get("message", ""),
                main_trace_id=main_trace_id,
                final_status=execution_status,
                action_type=execution_result.get("action_type", ""),
                target_object=execution_result.get("target_object", ""),
                execution_mode="simulation_only",
                real_execution_performed=execution_result.get("real_execution_performed", ""),
            )

        return rows

    add_entrypoint_row(
        rows,
        case_id=case_id,
        activity="needs_clarification",
        timestamp=completed_at,
        resource="process_improvement_entrypoint",
        status="needs_clarification",
        event_index=2,
        route=route,
        selected_specialist=selected_specialist,
        user_input=user_input,
        output_summary=route_decision.get("reason", ""),
    )

    return rows


def convert_entrypoint_traces_to_event_log(
    trace_path: Path = ENTRYPOINT_TRACE_PATH,
    output_path: Path = UNIFIED_EVENT_LOG_PATH,
) -> List[Dict[str, Any]]:
    """Convert current entrypoint traces into the unified process-improvement CSV."""
    records = read_jsonl(trace_path)

    rows: List[Dict[str, Any]] = []

    for record in records:
        rows.extend(entrypoint_record_to_event_rows(record))

    rows = sort_event_rows(rows)
    write_event_log(rows, output_path)

    return rows

if __name__ == "__main__":
    rows = convert_entrypoint_traces_to_event_log()
    print(f"Wrote {len(rows)} events to {UNIFIED_EVENT_LOG_PATH}")
