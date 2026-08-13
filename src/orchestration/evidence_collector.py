from __future__ import annotations

import asyncio
import os
from typing import Any

from mcp_client.process_mining_client import ProcessMiningMCPClient
from tool_registry.process_analysis_registry import build_process_analysis_tool_registry


MCP_SERVER_URL = os.getenv(
    "PROCESS_MCP_SERVER_URL",
    os.getenv("PROCESS_MINING_MCP_URL", "http://localhost:8000/mcp"),
)


async def collect_evidence(
    user_input: str,
    policy: Any,
    tool_plan: Any,
    event_log_path: str | None = None,
    documentation_path: str | None = None,
) -> dict[str, Any]:
    """
    Collect deterministic evidence via MCP tools.

    The LLM does not decide these tool calls.
    The controller/policy decides what evidence is required.
    """

    evidence: dict[str, Any] = {
        "tool_source": "mcp",
        "mcp_server_url": MCP_SERVER_URL,
        "collection_notes": [],
    }

    registry = build_process_analysis_tool_registry()
    registered_tools = {spec.name for spec in registry.list_tools()}
    steps = list(getattr(tool_plan, "steps", []))
    evidence["analysis_plan"] = {
        "objective": getattr(tool_plan, "objective", ""),
        "status": "planned" if steps else "empty",
        "steps": [vars(step) for step in steps],
    }
    evidence["tool_calls"] = []
    if not steps:
        evidence["collection_notes"].append(
            "No valid evidence collection steps were planned."
        )
        return evidence

    try:
        async with ProcessMiningMCPClient(MCP_SERVER_URL) as client:
            for step in steps:
                if step.tool_name != "retrieve_process_policy" and step.tool_name not in registered_tools:
                    evidence["tool_calls"].append(
                        {
                            "tool_name": step.tool_name,
                            "status": "rejected",
                            "evidence_key": step.evidence_key,
                            "reason": "Tool is not registered.",
                        }
                    )
                    continue
                try:
                    evidence[step.evidence_key] = await _call_planned_tool(
                        client,
                        step.tool_name,
                        step.arguments,
                        event_log_path,
                        documentation_path,
                    )
                    evidence["tool_calls"].append(
                        {"tool_name": step.tool_name, "status": "succeeded", "evidence_key": step.evidence_key}
                    )
                    evidence["collection_notes"].append(
                        f"Collected {step.evidence_key} via registered plan and MCP."
                    )
                except asyncio.CancelledError:
                    raise
                except Exception:
                    _record_unavailable_steps(evidence, steps, error_code="mcp_tool_unavailable")
                    break
    except asyncio.CancelledError:
        task = asyncio.current_task()
        if task is not None and task.cancelling():
            raise
        _record_unavailable_steps(evidence, steps, error_code="mcp_transport_unavailable")
    except BaseExceptionGroup as exc:
        task = asyncio.current_task()
        if (task is not None and task.cancelling()) or not _recoverable_exception_group(exc):
            raise
        _record_unavailable_steps(evidence, steps, error_code="mcp_transport_unavailable")
    except Exception:
        _record_unavailable_steps(evidence, steps, error_code="mcp_transport_unavailable")

    succeeded = any(call["status"] == "succeeded" for call in evidence["tool_calls"])
    transport_failed = bool(evidence.get("transport_error_code"))
    evidence["collection_status"] = (
        "partial" if succeeded and transport_failed
        else "unavailable" if transport_failed
        else "completed"
    )
    evidence["analysis_plan"]["status"] = evidence["collection_status"]

    return evidence


def _record_unavailable_steps(
    evidence: dict[str, Any],
    steps: list[Any],
    *,
    error_code: str,
) -> None:
    evidence["transport_error_code"] = error_code
    completed_keys = {
        call.get("evidence_key")
        for call in evidence["tool_calls"]
        if call.get("evidence_key")
    }
    for step in steps:
        if step.evidence_key in completed_keys:
            continue
        evidence["tool_calls"].append({
            "tool_name": step.tool_name,
            "status": "failed",
            "evidence_key": step.evidence_key,
            "error_code": error_code,
        })
        completed_keys.add(step.evidence_key)
    note = "The process-analysis service was unavailable; previously collected and local evidence remain usable."
    if note not in evidence["collection_notes"]:
        evidence["collection_notes"].append(note)


def _recoverable_exception_group(group: BaseExceptionGroup) -> bool:
    return all(
        _recoverable_exception_group(item)
        if isinstance(item, BaseExceptionGroup)
        else isinstance(item, (Exception, asyncio.CancelledError))
        for item in group.exceptions
    )


async def _call_planned_tool(
    client: ProcessMiningMCPClient,
    tool_name: str,
    arguments: dict[str, Any],
    event_log_path: str | None,
    documentation_path: str | None,
) -> Any:
    if tool_name == "find_transitions_by_keyword":
        return await client.find_transitions(arguments["keyword"], event_log_path=event_log_path)
    if tool_name == "get_average_waiting_times":
        return await client.get_average_waiting_times(event_log_path=event_log_path)
    if tool_name == "get_activity_statistics":
        return await client.get_activity_statistics(event_log_path=event_log_path)
    if tool_name == "get_case_durations":
        return await client.get_case_durations(event_log_path=event_log_path)
    if tool_name == "get_transition_waiting_times":
        return await client.get_transition_waiting_times(
            arguments["from_activity"],
            arguments["to_activity"],
            event_log_path=event_log_path,
        )
    if tool_name == "detect_repeated_activities":
        return await client.detect_rework_loops(event_log_path=event_log_path)
    if tool_name == "retrieve_process_policy":
        # Runtime RAG is scoped to the selected log.  A missing corpus must not
        # silently fall back to the repository-wide demo policy index.
        if documentation_path is None:
            return []
        return await client.retrieve_process_policy(
            **arguments,
            documentation_path=documentation_path,
        )
    raise ValueError(f"No MCP binding for registered tool: {tool_name}")
