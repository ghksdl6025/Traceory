"""Stable MCP tool surface for process mining, policy, approval, and simulation."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from tools.documentation_tools import retrieve_process_policy_core
from tools.business_file_tools import (
    profile_business_file as profile_business_file_core,
    validate_business_relationship as validate_business_relationship_core,
)

from orchestration.action_approval import (
    create_approval_request_from_parts,
    record_approval_decision_by_id,
    simulate_action_execution_by_approval_id
)
from tool_registry.process_analysis_registry import build_process_analysis_tool_registry

PROCESS_ANALYSIS_TOOL_REGISTRY = build_process_analysis_tool_registry()
PROCESS_ANALYSIS_TOOL_CALL_RECORDS: list[dict] = []

def _call_process_analysis_tool(tool_name: str, arguments: dict | None = None) -> dict:
    """Call a controlled process analysis tool through the registry.
    
    MCP public tool names stay stable. The registry call record is stored separately for debug.
    """
    record = PROCESS_ANALYSIS_TOOL_REGISTRY.call_tool(tool_name, arguments or {})
    _record_process_analysis_tool_call(record)
    
    if record.status != "succeeded":
        return {
            "status": record.status,
            "tool_name": record.tool_name,
            "error": record.error,
            "result": None,
        }
    return record.result


def _with_event_log_path(arguments: dict[str, Any], event_log_path: str | None) -> dict[str, Any]:
    if event_log_path is not None:
        arguments["event_log_path"] = event_log_path
    return arguments

def _serialize_tool_call_record(record) -> dict:
    """Serialize a registry tool call record for debug metadata."""
    if hasattr(record, 'model_dump'):
        return record.model_dump(mode='json')
    
    if hasattr(record, 'dict'):
        return record.dict()
    
    return {
        "tool_name": getattr(record, 'tool_name', None),
        "arguments": getattr(record, 'arguments', None),
        "status": getattr(record, 'status', None),
        "error": getattr(record, 'error', None),
        "result": getattr(record, 'result', None),
    }

def _record_process_analysis_tool_call(record) -> None:
    """Store a process analysis registry call record.
    This is intentionally separate from MCP tool return values so that public MCP output schemas remain stable.
    """
    PROCESS_ANALYSIS_TOOL_CALL_RECORDS.append(_serialize_tool_call_record(record))

def get_process_analysis_tool_call_records() -> list[dict]:
    """Return recorded process analysis registry call for debug"""
    return list(PROCESS_ANALYSIS_TOOL_CALL_RECORDS)

def clear_process_analysis_tool_call_records() -> None:
    """Clear recorded process analysis registry call for debug"""
    PROCESS_ANALYSIS_TOOL_CALL_RECORDS.clear()

mcp = FastMCP("Process Mining MCP Server", json_response=True)


@mcp.tool()
def profile_business_file(file_path: str) -> dict[str, Any]:
    """Return read-only structural metadata for one local CSV or XLSX file."""
    return {"result": profile_business_file_core(file_path)}


@mcp.tool()
def validate_business_relationship(
    left_file_path: str,
    left_column: str,
    right_file_path: str,
    right_column: str,
) -> dict[str, Any]:
    """Check an AI-proposed file relationship against actual source values."""
    return {
        "result": validate_business_relationship_core(
            left_file_path,
            left_column,
            right_file_path,
            right_column,
        )
    }

@mcp.tool()
def find_transitions(keyword: str, event_log_path: str | None = None) -> dict[str, Any]:
    """
    Find process transitions related to a business keyword.

    Example keywords:
    - approval
    - shipment
    - invoice
    - order
    """
    return {
        "result": _call_process_analysis_tool(
            "find_transitions_by_keyword",
            _with_event_log_path({"keyword": keyword}, event_log_path),
        )
    }

@mcp.tool()
def get_average_waiting_times(event_log_path: str | None = None) -> dict[str, Any]:
    """
    Return average waiting times between directly-following activities.
    Useful for bottleneck questions.
    """
    return {
        "result": _call_process_analysis_tool(
            "get_average_waiting_times",
            _with_event_log_path({}, event_log_path),
        )
    }


@mcp.tool()
def detect_rework_loops(event_log_path: str | None = None) -> dict[str, Any]:
    """
    Return cases with repeated activities, useful for loop or workaround questions.
    """
    return {
        "result": _call_process_analysis_tool(
            "detect_repeated_activities",
            _with_event_log_path({}, event_log_path),
        )
    }


@mcp.tool()
def get_activity_statistics(event_log_path: str | None = None) -> dict[str, Any]:
    """
    Return activity frequencies for a basic event-log overview.
    """
    return {
        "result": _call_process_analysis_tool(
            "get_activity_statistics",
            _with_event_log_path({}, event_log_path),
        )
    }

@mcp.tool()
def get_transition_waiting_times(
    from_activity: str,
    to_activity: str,
    event_log_path: str | None = None,
) -> dict[str, Any]:
    """
    Return case-level waiting times for a selected transition.
    Useful for checking whether a specific step is delayed.
    """
    return {
        "result": _call_process_analysis_tool(
            "get_transition_waiting_times",
            _with_event_log_path(
                {"from_activity": from_activity, "to_activity": to_activity},
                event_log_path,
            ),
        )
    }

@mcp.tool()
def get_case_durations(event_log_path: str | None = None) -> dict[str, Any]:
    """
    Return case-level durations.
    Useful for identifying slow cases.
    """
    return {
        "result": _call_process_analysis_tool(
            "get_case_durations",
            _with_event_log_path({}, event_log_path),
        )
    }

@mcp.tool()
def retrieve_process_policy(
    query: str,
    top_k: int = 3,
    documentation_path: str | None = None,
) -> dict[str, Any]:
    """
    Retrieve relevant process documentation, SLA, or policy evidence.
    """
    return {"result": retrieve_process_policy_core(query, top_k, documentation_path)}

@mcp.tool()
def create_approval_request(
    trace_id: str, user_input: str, proposed_action: dict, risk_assessment: dict
) -> dict:
    """
    Create a pending approval request for a proposed process action.
    This tool does not execute the action.
    """

    return create_approval_request_from_parts(
        trace_id=trace_id,
        user_input=user_input,
        proposed_action=proposed_action,
        risk_assessment=risk_assessment,
    )

@mcp.tool()
def record_approval_decision(
    approval_id: str, approved: bool, reason: str
) -> dict:
    """
    Record a human approval or rejection decision for a pending approval request.
    """

    return record_approval_decision_by_id(
        approval_id=approval_id,
        approved=approved,
        reason=reason,
    )

@mcp.tool()
def simulate_action_execution(
    approval_id: str
) -> dict:
    """
    Simulate execution of an approved action. No real-world system is changed.
    """

    return simulate_action_execution_by_approval_id(
        approval_id=approval_id,
    )

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
