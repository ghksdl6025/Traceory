from dataclasses import dataclass, field
from typing import Any, List

from orchestration.evidence_policy import EvidencePolicy
from tool_registry.process_analysis_registry import build_process_analysis_tool_registry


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

def infer_keyword_for_business_step(user_question: str) -> str | None:
    q = user_question.lower()

    keyword_map = {
         "approval": ["approval", "approve", "approved"],
         "shipment": ["shipment", "shipped", "ship", "shipping"],
         "invoice": ["invoice", "billing", "bill"],
         "payment": ["payment", "pay"],
         "delivery": ["delivery", "deliver"],
         "order": ["order"],
         "review": ["review"]
    }

    for canonical_keyword, variants in keyword_map.items():
         if any(variant in q for variant in variants):
              return canonical_keyword
    
    return None

def create_tool_plan(user_question: str, policy: EvidencePolicy) -> ToolPlan:
    """
    Create a deterministic tool plan from the evidence policy.

    This does not execute tools yet.
    It gives the agent a clearer plan so that tool choice is less dependent
    on the model's own judgment.
    """
    plan = ToolPlan(
        objective=f"Answer the current question from verified evidence: {user_question.strip()}"
    )

    if policy.needs_event_log:
        plan.required_evidence.append("event_log")

    if policy.needs_documentation:
        plan.required_evidence.append("process_documentation")

    business_keyword = infer_keyword_for_business_step(user_question)
    wants_loop_analysis = any(
        keyword in user_question.lower()
        for keyword in ["loop", "loops", "rework", "workaround", "repeat", "repeated"]
    )
    wants_log_overview = any(
        keyword in user_question.lower()
        for keyword in [
            "what is this log about",
            "what is the log about",
            "what is this event log about",
            "what is our event log about",
            "event log about",
            "describe this log",
            "describe this event log",
            "summarize this log",
            "summarize this event log",
            "overview",
            "what process",
            "problem in this log",
            "problems in this log",
            "issue in this log",
            "issues in this log",
            "anything wrong",
            "main problem",
            "main issue",
        ]
    )

    if policy.needs_clarification_check and business_keyword:
        plan.recommended_tools.append("find_transitions_by_keyword")
        plan.planning_notes.append(
            f"Search for transitions related to business keyword '{business_keyword}'."
        )

    if policy.needs_waiting_time and not policy.needs_clarification_check:
        plan.recommended_tools.append("get_average_waiting_times")
        plan.planning_notes.append(
            "Use average waiting times to identify the main delay or bottleneck."
        )

    if wants_log_overview:
        plan.recommended_tools.append("get_activity_statistics")
        plan.planning_notes.append(
            "Use activity frequencies to summarize what the uploaded event log contains."
        )

    if policy.needs_case_level_analysis:
        plan.recommended_tools.append("get_case_durations")
        plan.planning_notes.append(
            "Use case durations for case-level and outlier evidence."
        )

    if wants_loop_analysis:
        plan.recommended_tools.append("detect_repeated_activities")
        plan.planning_notes.append(
            "Use repeated-activity detection to identify loop or workaround patterns."
        )

    if policy.needs_documentation:
        plan.recommended_tools.append("retrieve_process_policy")
        plan.planning_notes.append(
            "Retrieve process documentation to ground SLA, policy, causes, or next-check recommendations."
        )

    # Fallback for general bottleneck questions
    if not plan.recommended_tools and policy.needs_waiting_time:
        plan.recommended_tools.append("get_average_waiting_times")

    # Remove duplicates while preserving order
    seen = set()
    plan.recommended_tools = [
        tool for tool in plan.recommended_tools
        if not (tool in seen or seen.add(tool))
    ]

    registry = build_process_analysis_tool_registry()
    plan.registered_tool_catalog = [spec.name for spec in registry.list_tools()]
    keyword = infer_keyword_for_business_step(user_question)
    step_definitions = {
        "find_transitions_by_keyword": (
            "transition_candidates",
            "Find process transitions matching the business term.",
            {"keyword": keyword} if keyword else {},
        ),
        "get_average_waiting_times": (
            "average_waiting_times",
            "Calculate waiting time between directly-following activities.",
            {},
        ),
        "get_activity_statistics": (
            "activity_statistics",
            "Summarize the event log from activity frequencies.",
            {},
        ),
        "get_case_durations": (
            "case_durations",
            "Calculate case-level duration and outlier evidence.",
            {},
        ),
        "detect_repeated_activities": (
            "rework_loops",
            "Detect repeated activities as rework-loop evidence.",
            {},
        ),
        "retrieve_process_policy": (
            "documentation_evidence",
            "Retrieve internal policy and process documentation.",
            {"query": user_question, "top_k": 3},
        ),
    }
    for tool_name in plan.recommended_tools:
        evidence_key, purpose, arguments = step_definitions[tool_name]
        registered = tool_name in plan.registered_tool_catalog
        plan.steps.append(
            AnalysisStep(
                tool_name=tool_name,
                evidence_key=evidence_key,
                purpose=purpose,
                arguments=arguments,
                registered=registered,
            )
        )

    return plan


def format_tool_plan_for_agent(plan: ToolPlan) -> str:
    if not plan.recommended_tools:
        tool_text = "- No specific tool plan inferred."
    else:
        tool_text = "\n".join(
            f"- {tool}" for tool in plan.recommended_tools
        )

    if not plan.required_evidence:
        evidence_text = "- No required evidence inferred."
    else:
        evidence_text = "\n".join(
            f"- {evidence}" for evidence in plan.required_evidence
        )

    if not plan.planning_notes:
        notes_text = "- No planning notes."
    else:
        notes_text = "\n".join(
            f"- {note}" for note in plan.planning_notes
        )

    return (
        "Controller tool plan:\n"
        "Recommended tools:\n"
        f"{tool_text}\n\n"
        "Required evidence:\n"
        f"{evidence_text}\n\n"
        "Planning notes:\n"
        f"{notes_text}"
    )
