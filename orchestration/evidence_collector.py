from __future__ import annotations

import os
from typing import Any

from mcp_client.process_mining_client import ProcessMiningMCPClient


MCP_SERVER_URL = os.getenv(
    "PROCESS_MINING_MCP_URL",
    "http://localhost:8000/mcp",
)


async def collect_evidence(
    user_input: str,
    policy: Any,
    tool_plan: Any,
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

    async with ProcessMiningMCPClient(MCP_SERVER_URL) as client:
        if getattr(policy, "needs_clarification_check", False):
            # Simple keyword-based transition discovery.
            keyword = _infer_business_keyword(user_input)
            if keyword:
                evidence["transition_candidates"] = await client.find_transitions(
                    keyword
                )
                evidence["collection_notes"].append(
                    f"Collected transition candidates for keyword: {keyword}"
                )

        if getattr(policy, "needs_waiting_time", False):
            evidence["average_waiting_times"] = await client.get_average_waiting_times()
            evidence["collection_notes"].append(
                "Collected average transition waiting times via MCP."
            )

        if getattr(policy, "needs_case_level_analysis", False):
            evidence["case_durations"] = await client.get_case_durations()
            evidence["collection_notes"].append(
                "Collected case durations via MCP."
            )

        if getattr(policy, "needs_documentation", False):
            evidence["documentation_evidence"] = await client.retrieve_process_policy(
                query=user_input,
                top_k=3,
            )
            evidence["collection_notes"].append(
                "Collected process documentation evidence via MCP."
            )

    return evidence

def format_collected_evidence_for_agent(
    collected_evidence: dict[str, Any],
) -> str:
    """
    Format collected evidence into a readable text block for the answer-generation agent.
    """

    if not collected_evidence:
        return "No evidence was collected."

    lines: list[str] = []
    lines.append("Collected evidence:")
    lines.append("")

    tool_source = collected_evidence.get("tool_source", "unknown")
    lines.append(f"- Tool source: {tool_source}")

    mcp_server_url = collected_evidence.get("mcp_server_url")
    if mcp_server_url:
        lines.append(f"- MCP server: {mcp_server_url}")

    collection_notes = collected_evidence.get("collection_notes", [])
    if collection_notes:
        lines.append("")
        lines.append("Collection notes:")
        for note in collection_notes:
            lines.append(f"- {note}")

    transition_candidates = collected_evidence.get("transition_candidates")
    if transition_candidates:
        lines.append("")
        lines.append("Transition candidates:")
        lines.append(str(transition_candidates))

    average_waiting_times = collected_evidence.get("average_waiting_times")
    if average_waiting_times:
        lines.append("")
        lines.append("Average waiting times:")
        lines.append(str(average_waiting_times))

    case_durations = collected_evidence.get("case_durations")
    if case_durations:
        lines.append("")
        lines.append("Case durations:")
        lines.append(str(case_durations))

    documentation_evidence = collected_evidence.get("documentation_evidence")
    if documentation_evidence:
        lines.append("")
        lines.append("Documentation evidence:")
        lines.append(str(documentation_evidence))

    return "\n".join(lines)


CollectedEvidence = dict[str, Any]

def print_collected_evidence_debug(collected_evidence: dict[str, Any]) -> None:
    """
    Print a compact debug summary of collected evidence.

    This is used by app.py for development/debugging only.
    """
    print("\n[DEBUG] Collected evidence")
    print("-" * 60)

    if not collected_evidence:
        print("No evidence collected.")
        print("-" * 60)
        return

    print("Tool source:", collected_evidence.get("tool_source"))
    print("MCP server:", collected_evidence.get("mcp_server_url"))

    for key, value in collected_evidence.items():
        if key in {"tool_source", "mcp_server_url"}:
            continue

        if isinstance(value, list):
            print(f"{key}: {len(value)} item(s)")
            if value:
                print("  first item:", value[0])
        elif isinstance(value, dict):
            print(f"{key}: {list(value.keys())}")
        else:
            print(f"{key}: {value}")

    print("-" * 60)

def _infer_business_keyword(user_input: str) -> str | None:
    text = user_input.lower()

    keyword_candidates = [
        "approval",
        "shipment",
        "invoice",
        "order",
        "payment",
        "delivery",
    ]

    for keyword in keyword_candidates:
        if keyword in text:
            return keyword

    return None

def has_tool_failure(collected_evidence: dict[str, Any]) -> bool:
    """
    Detect whether collected evidence contains MCP/tool failure messages.
    """
    failure_markers =[
        "Unknown tool",
        "Connection refused",
        "MCP client session is not initialized",
        "Error",
        "Exception"
    ]

    def contains_failure(value: Any) -> bool:
        if isinstance(value, str):
            return any(marker in value for marker in failure_markers)
        if isinstance(value, dict):
            return any(contains_failure(v) for v in value.values())
        if isinstance(value, list):
            return any(contains_failure(v) for v in value)
        return False
    return contains_failure(collected_evidence)

def needs_clarification_from_evidence(
        collected_evidence: dict[str, Any]
) -> bool:
    """
    Decide whether the collected evidence is ambiguous enough to ask clarification.
    """
    candidates = collected_evidence.get("transition_candidates")

    if not candidates:
        return False
    
    if isinstance(candidates, list):
        if len(candidates) ==1 and isinstance(candidates[0], dict):
            message = candidates[0].get("message", "").lower()
            if "no transactions found" in message:
                return True
        if len(candidates) >1:    
            return True
    return False

