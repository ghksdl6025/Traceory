from dataclasses import dataclass, field
from typing import Any, List

from pi_schemas.multi_agent import AnalysisPlanningResult
from tool_registry.process_analysis_registry import build_process_analysis_tool_registry


STEP_DEFINITIONS = {
    "find_transitions_by_keyword": ("transition_candidates", "Find transitions matching a business term."),
    "get_average_waiting_times": ("average_waiting_times", "Calculate directly-following waiting times."),
    "get_activity_statistics": ("activity_statistics", "Summarize activity frequencies."),
    "get_case_durations": ("case_durations", "Calculate case durations and outliers."),
    "get_transition_waiting_times": ("transition_waiting_times", "Calculate one transition's waiting times."),
    "detect_repeated_activities": ("rework_loops", "Detect repeated activities as loop evidence."),
    "retrieve_process_policy": ("documentation_evidence", "Retrieve internal process documentation."),
}


@dataclass
class AnalysisStep:
    tool_name: str
    evidence_key: str
    purpose: str
    arguments: dict[str, Any] = field(default_factory=dict)
    registered: bool = True


@dataclass
class ToolPlan:
    objective: str = "Answer the current question from verified evidence."
    recommended_tools: List[str] = field(default_factory=list)
    required_evidence: List[str] = field(default_factory=list)
    planning_notes: List[str] = field(default_factory=list)
    steps: List[AnalysisStep] = field(default_factory=list)
    registered_tool_catalog: List[str] = field(default_factory=list)


def validate_agent_tool_plan(
    user_question: str,
    planning_result: AnalysisPlanningResult,
) -> ToolPlan:
    """Accept only registered tools with complete required arguments."""

    registry = build_process_analysis_tool_registry()
    specs = {spec.name: spec for spec in registry.list_tools()}
    plan = ToolPlan(
        objective=(
            planning_result.objective.strip()
            or f"Answer from verified evidence: {user_question.strip()}"
        ),
        planning_notes=list(planning_result.planning_notes),
        registered_tool_catalog=[*specs, "retrieve_process_policy"],
    )
    seen: set[str] = set()
    for request in planning_result.tool_requests:
        name = request.tool_name
        if name in seen or name not in STEP_DEFINITIONS:
            continue
        if name not in specs and name != "retrieve_process_policy":
            continue
        required = specs[name].input_schema.get("required", []) if name in specs else []
        arguments = dict(request.arguments)
        if name == "retrieve_process_policy":
            try:
                top_k = int(arguments.get("top_k", 3))
            except (TypeError, ValueError):
                top_k = 3
            arguments = {
                "query": str(arguments.get("query") or user_question),
                "top_k": max(1, min(top_k, 10)),
            }
        if any(arguments.get(key) in {None, ""} for key in required):
            continue
        evidence_key, default_purpose = STEP_DEFINITIONS[name]
        plan.steps.append(
            AnalysisStep(
                tool_name=name,
                evidence_key=evidence_key,
                purpose=request.purpose.strip() or default_purpose,
                arguments=arguments,
            )
        )
        seen.add(name)

    if not any(step.tool_name != "retrieve_process_policy" for step in plan.steps):
        evidence_key, purpose = STEP_DEFINITIONS["get_activity_statistics"]
        plan.steps.insert(
            0,
            AnalysisStep(
                tool_name="get_activity_statistics",
                evidence_key=evidence_key,
                purpose=purpose,
            ),
        )
    plan.recommended_tools = [step.tool_name for step in plan.steps]
    plan.required_evidence = [step.evidence_key for step in plan.steps]
    return plan
