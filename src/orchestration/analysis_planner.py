import json
from typing import Any

from agents import Runner

from orchestration.evidence_policy import EvidencePolicy
from orchestration.tool_planner import ToolPlan, validate_agent_tool_plan
from pi_agents.multi_agent_agents import build_analysis_planner_agent
from tool_registry.process_analysis_registry import build_process_analysis_tool_registry


async def run_analysis_planner(
    *,
    user_input: str,
    analysis_context: dict[str, Any] | None = None,
    model: str | None = None,
) -> tuple[EvidencePolicy, ToolPlan]:
    """Ask the head planner for a constrained evidence-collection plan."""

    registry = build_process_analysis_tool_registry()
    catalog = [spec.model_dump(mode="json") for spec in registry.list_tools()]
    catalog.append(
        {
            "name": "retrieve_process_policy",
            "description": "Retrieve internal process documentation relevant to the question.",
            "input_schema": {"required": ["query"], "properties": {"query": {"type": "string"}, "top_k": {"type": "integer"}}},
        }
    )
    result = await Runner.run(
        build_analysis_planner_agent(model),
        input=json.dumps(
            {
                "user_input": user_input,
                "analysis_context": analysis_context or {},
                "registered_tool_catalog": catalog,
            },
            ensure_ascii=False,
            default=str,
        ),
        max_turns=1,
    )
    plan = validate_agent_tool_plan(user_input, result.final_output)
    tools = set(plan.recommended_tools)
    policy = EvidencePolicy(
        needs_event_log=bool(tools - {"retrieve_process_policy"}),
        needs_waiting_time=bool(tools & {"get_average_waiting_times", "get_transition_waiting_times"}),
        needs_case_level_analysis=bool(tools & {"get_case_durations", "detect_repeated_activities"}),
        needs_documentation="retrieve_process_policy" in tools,
        needs_clarification_check="find_transitions_by_keyword" in tools,
        reason="Evidence requirements selected by the constrained head planner.",
    )
    return policy, plan
