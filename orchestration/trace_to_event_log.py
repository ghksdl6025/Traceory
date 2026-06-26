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

EVENT_LOG_FIELDS = [
    "case_id",
    "activity",
    "timestamp",
    "resource",
    "lifecycle",
    "status",
    "event_index",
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
]


def read_jsonl(path: Path) -> Iterable[Dict[str, Any]]:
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
    if not value:
        return datetime.utcnow()

    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return datetime.utcnow()


def stringify_tools(tools: Any) -> str:
    if not tools:
        return ""

    if isinstance(tools, list):
        return ";".join(str(tool) for tool in tools)

    return str(tools)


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
    records = read_jsonl(trace_path)

    rows: List[Dict[str, Any]] = []

    for record in records:
        rows.extend(trace_record_to_event_rows(record))
    rows.extend(approval_records_to_event_rows())
    rows.extend(execution_records_to_event_rows())

    rows = sorted(rows, key=lambda row: (row.get("case_id", ""), int(row.get("event_index", 0)), row.get("timestamp", "")))

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=EVENT_LOG_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    return rows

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

if __name__ == "__main__":
    rows = convert_traces_to_event_log()
    print(f"Wrote {len(rows)} events to {DEFAULT_EVENT_LOG_PATH}")