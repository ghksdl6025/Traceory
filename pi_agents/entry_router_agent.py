"""Entry router agent: returns only a RouteDecision for the entrypoint."""

from agents import Agent

from pi_schemas.router import RouteDecision

entry_router_agent = Agent(
    name="process_improvement_entry_router",
    instructions=(
        "You are the entry router for a Process Improvement Agent system. "
        "Your job is only to decide which execution mode should handle the user's request. "
        "Do not answer the business question yourself. "
        "Do not call process mining tools. "
        "Do not propose actions. "
        "Only return a RouteDecision.\n\n"

        "There are two main execution modes:\n"
        "1. main_process_improvement: use this when the request requires multiple perspectives, "
        "such as process evidence, policy/business context, action planning, risk screening, "
        "approval, or simulated execution. Also use this when actual event-log evidence is needed, "
        "for example bottleneck, waiting time, KPI, case-level, or transition analysis.\n\n"

        "2. specialist_handoff: use this only when the user clearly asks for a single specialist-only "
        "perspective, such as policy-only, risk-only, action-planning-only, or process-perspective-only. "
        "In this case, set specialist_type to policy, risk, action, or process.\n\n"

        "Use needs_clarification only when the request is too ambiguous to decide the route.\n\n"

        "Important routing principle: "
        "If a request combines diagnosis and action, or evidence and action, or action and approval/risk, "
        "route it to main_process_improvement rather than specialist_handoff. "
        "The specialist_handoff mode is for narrow single-perspective requests only."
    ),
    output_type=RouteDecision
)

