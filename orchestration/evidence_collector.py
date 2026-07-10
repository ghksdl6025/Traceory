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
    event_log_path: str | None = None,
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
                    keyword,
                    event_log_path=event_log_path,
                )
                evidence["collection_notes"].append(
                    f"Collected transition candidates for keyword: {keyword}"
                )

        if getattr(policy, "needs_waiting_time", False):
            evidence["average_waiting_times"] = await client.get_average_waiting_times(
                event_log_path=event_log_path
            )
            evidence["collection_notes"].append(
                "Collected average transition waiting times via MCP."
            )

        if getattr(policy, "needs_case_level_analysis", False):
            evidence["case_durations"] = await client.get_case_durations(
                event_log_path=event_log_path
            )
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
