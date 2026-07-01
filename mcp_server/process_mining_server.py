"""Stable MCP tool surface for process mining, policy, approval, and simulation."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from tools.documentation_tools import retrieve_process_documentation_core

from orchestration.action_approval import (
    create_approval_request_from_parts,
    record_approval_decision_by_id,
    simulate_action_execution_by_approval_id
)
from tool_registry.process_analysis_registry import build_process_analysis_tool_registry

PROCESS_ANALYSIS_TOOL_REGISTRY = build_process_analysis_tool_registry()

def _call_process_analysis_tool(tool_name: str, arguments: dict | None = None) -> dict:
    """Call a controlled process analysis tool through the registry.
    
    MCP public tool names stay stable. Internally, dispatch goes through the controlled registry so unknown/disabled tools are rejected.
    """
    record = PROCESS_ANALYSIS_TOOL_REGISTRY.call_tool(tool_name, arguments or {})

    if record.status != "succeeded":
        return {
            "status": record.status,
            "tool_name": record.tool_name,
            "error": record.error,
            "result": None,
        }
    return record.result

mcp = FastMCP("Process Mining MCP Server", json_response=True)

@mcp.tool()
def find_transitions(keyword: str) -> dict[str, Any]:
    """
    Find process transitions related to a business keyword.

    Example keywords:
    - approval
    - shipment
    - invoice
    - order
    """
    return _call_process_analysis_tool("find_transitions", {"keyword": keyword})

@mcp.tool()
def get_average_waiting_times() -> dict[str, Any]:
    """
    Return average waiting times between directly-following activities.
    Useful for bottleneck questions.
    """
    return _call_process_analysis_tool("get_average_waiting_times", {})

@mcp.tool()
def get_transition_waiting_times(
    from_activity: str,
    to_activity: str,
) -> dict[str, Any]:
    """
    Return case-level waiting times for a selected transition.
    Useful for checking whether a specific step is delayed.
    """
    return _call_process_analysis_tool("get_transition_waiting_times", {"from_activity": from_activity, "to_activity": to_activity})

@mcp.tool()
def get_case_durations() -> dict[str, Any]:
    """
    Return case-level durations.
    Useful for identifying slow cases.
    """
    return _call_process_analysis_tool("get_case_durations", {})

@mcp.tool()
def retrieve_process_policy(query: str, top_k: int = 3) -> list[dict[str, Any]]:
    """
    Retrieve relevant process documentation, SLA, or policy evidence.
    """
    return retrieve_process_documentation_core(query, top_k)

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
