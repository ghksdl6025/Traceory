from typing import Literal

from pi_schemas.multi_agent import MultiAgentDiagnosisAnswer, SupervisorNextStep


RuntimeRoute = Literal[
    "answer_now",
    "web_followup",
    "tool_proposal",
    "custom_analysis",
    "approval_handoff",
    "clarification",
    "partial",
    "blocked",
    "failure",
]


def decide_runtime_route(
    answer: MultiAgentDiagnosisAnswer,
    *,
    allow_custom_analysis: bool,
) -> RuntimeRoute:
    """Choose one route without performing I/O or mutating runtime state."""

    next_step = SupervisorNextStep(answer.next_step)
    if next_step == SupervisorNextStep.REQUEST_HUMAN_APPROVAL:
        return "approval_handoff"
    if next_step == SupervisorNextStep.ANSWER_NOW:
        return "blocked" if answer.status == "blocked_by_risk" else "answer_now"
    if next_step == SupervisorNextStep.REQUEST_WEB_EVIDENCE:
        return "web_followup"
    if next_step == SupervisorNextStep.STORE_TOOL_PROPOSAL:
        return "custom_analysis" if allow_custom_analysis else "tool_proposal"
    if next_step == SupervisorNextStep.ASK_CLARIFICATION:
        return "clarification"
    if next_step == SupervisorNextStep.STOP_LOW_CONFIDENCE:
        return "partial"
    return "failure"
