from collections.abc import Callable
from typing import Any

from tool_registry.registry import ToolRegistry
from tool_registry.schemas import (
    ApprovalRequirement,
    EvidenceType,
    ToolSafetyLevel,
    ToolSpec,
)

from tools.event_log_tools import (
    detect_rework_loops_core,
    find_transitions_by_keyword_core,
    get_activity_statistics_core,
    get_average_waiting_times_core,
    get_case_durations_core,
    get_transition_waiting_times_core,
)


READ_ONLY_PROCESS_ANALYSIS_CONSTRAINTS = [
    "Read-only process analysis tool.",
    "Does not execute business actions.",
    "Does not modify source event logs.",
    "Does not create, update, approve, reject, or delete business records.",
]


def _register_read_only_process_tool(
    registry: ToolRegistry,
    *,
    name: str,
    description: str,
    input_schema: dict[str, Any],
    output_schema: dict[str, Any],
    handler: Callable[..., Any],
) -> None:
    registry.register(
        ToolSpec(
            name=name,
            description=description,
            input_schema=input_schema,
            output_schema=output_schema,
            required_evidence=[EvidenceType.EVENT_LOG],
            approval_requirement=ApprovalRequirement.NONE,
            safety_level=ToolSafetyLevel.READ_ONLY,
            safety_constraints=READ_ONLY_PROCESS_ANALYSIS_CONSTRAINTS,
        ),
        handler,
    )


def build_process_analysis_tool_registry() -> ToolRegistry:
    """Build the static registry for controlled process analysis tools."""

    registry = ToolRegistry()

    _register_read_only_process_tool(
        registry,
        name="find_transitions_by_keyword",
        description="Find directly-following activity transitions related to a business keyword.",
        input_schema={
            "type": "object",
            "properties": {
                "keyword": {"type": "string"},
            },
            "required": ["keyword"],
        },
        output_schema={"type": "object"},
        handler=find_transitions_by_keyword_core,
    )

    _register_read_only_process_tool(
        registry,
        name="detect_repeated_activities",
        description="Detect cases with repeated activities as a simple rework-loop signal.",
        input_schema={
            "type": "object",
            "properties": {},
            "required": [],
        },
        output_schema={"type": "object"},
        handler=detect_rework_loops_core,
    )

    _register_read_only_process_tool(
        registry,
        name="get_activity_statistics",
        description="Return activity frequencies for a basic event-log overview.",
        input_schema={
            "type": "object",
            "properties": {},
            "required": [],
        },
        output_schema={"type": "object"},
        handler=get_activity_statistics_core,
    )

    _register_read_only_process_tool(
        registry,
        name="get_average_waiting_times",
        description="Compute average waiting times between directly-following activities in the event log.",
        input_schema={
            "type": "object",
            "properties": {},
            "required": [],
        },
        output_schema={"type": "object"},
        handler=get_average_waiting_times_core,
    )

    _register_read_only_process_tool(
        registry,
        name="get_case_durations",
        description="Compute case-level process durations from the event log.",
        input_schema={
            "type": "object",
            "properties": {},
            "required": [],
        },
        output_schema={"type": "object"},
        handler=get_case_durations_core,
    )

    _register_read_only_process_tool(
        registry,
        name="get_transition_waiting_times",
        description="Compute waiting times for a selected transition between two activities.",
        input_schema={
            "type": "object",
            "properties": {
                "from_activity": {"type": "string"},
                "to_activity": {"type": "string"},
            },
            "required": ["from_activity", "to_activity"],
        },
        output_schema={"type": "object"},
        handler=get_transition_waiting_times_core,
    )

    return registry
