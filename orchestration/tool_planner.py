from dataclasses import dataclass, field
from typing import List

from orchestration.evidence_policy import EvidencePolicy

@dataclass
class ToolPlan:
     recommended_tools: List[str] = field(default_factory=list)
     required_evidence: List[str] = field(default_factory=list)
     planning_notes: List[str] = field(default_factory=list)

def infer_keyword_for_business_step(user_question: str) -> str | None:
    q = user_question.lower()

    keyword_map = {
         "approval": ["approval", "approve", "approved"],
         "shipment": ["shipment", "shipped", "ship", "shipping"],
         "invoice": ["invoice", "billing", "bill"],
         "payment": ["payment", "pay"],
         "delivery": ["delivery", "deliver"],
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
    plan = ToolPlan()

    if policy.needs_event_log:
        plan.required_evidence.append("event_log")

    if policy.needs_documentation:
        plan.required_evidence.append("process_documentation")

    business_keyword = infer_keyword_for_business_step(user_question)

    if policy.needs_clarification_check and business_keyword:
        plan.recommended_tools.append("find_transitions_by_keyword")
        plan.planning_notes.append(
            f"Search for transitions related to business keyword '{business_keyword}'."
        )

    if policy.needs_waiting_time and not policy.needs_clarification_check:
        plan.recommended_tools.append("get_average_waiting_time_between_activities")
        plan.planning_notes.append(
            "Use average waiting times to identify the main delay or bottleneck."
        )

    if policy.needs_case_level_analysis:
        plan.recommended_tools.append("get_transition_waiting_times")
        plan.planning_notes.append(
            "Use per-case transition waiting times when a specific transition is identified."
        )

    if policy.needs_documentation:
        plan.recommended_tools.append("retrieve_process_documentation")
        plan.planning_notes.append(
            "Retrieve process documentation to ground SLA, policy, causes, or next-check recommendations."
        )

    # Fallback for general bottleneck questions
    if not plan.recommended_tools and policy.needs_waiting_time:
        plan.recommended_tools.append("get_average_waiting_time_between_activities")

    # Remove duplicates while preserving order
    seen = set()
    plan.recommended_tools = [
        tool for tool in plan.recommended_tools
        if not (tool in seen or seen.add(tool))
    ]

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