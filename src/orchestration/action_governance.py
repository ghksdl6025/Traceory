from typing import Literal

from pi_schemas.multi_agent import MultiAgentDiagnosisAnswer, SupervisorNextStep


ActionGovernance = Literal[
    "no_action",
    "approval_not_required",
    "approval_required",
    "invalid_missing_risk",
]


class MissingRiskAssessmentError(ValueError):
    pass


def missing_risk_block_notice() -> str:
    return (
        "The proposed action was blocked because no risk assessment was provided. "
        "No approval request or simulation was created."
    )


def classify_action_governance(answer: MultiAgentDiagnosisAnswer) -> ActionGovernance:
    action = answer.proposed_action
    if action is None or action.action_type == "no_action":
        return "no_action"
    if answer.risk_assessment is None:
        return "invalid_missing_risk"
    if (
        action.execution_mode == "requires_human_approval"
        or answer.risk_assessment.human_approval_required
    ):
        return "approval_required"
    return "approval_not_required"


def suppress_unrequested_action(
    answer: MultiAgentDiagnosisAnswer,
    *,
    raw_user_question: str,
) -> MultiAgentDiagnosisAnswer:
    if answer.proposed_action is None or _user_requested_action(raw_user_question):
        return answer
    return answer.model_copy(
        update={
            "status": "answered",
            "proposed_action": None,
            "risk_assessment": None,
            "next_step": SupervisorNextStep.ANSWER_NOW,
            "final_answer_ready": True,
        }
    )


def _user_requested_action(raw_user_question: str) -> bool:
    text = raw_user_question.lower()
    return any(
        phrase in text
        for phrase in [
            "action",
            "apply",
            "approve",
            "trigger",
            "execute",
            "notify",
            "task",
            "ticket",
            "remediation",
            "before applying",
        ]
    )


def enforce_action_approval_consistency(
    answer: MultiAgentDiagnosisAnswer,
) -> MultiAgentDiagnosisAnswer:
    """Require approval mode when risk screening requires human approval."""

    action = answer.proposed_action
    if classify_action_governance(answer) != "approval_required":
        return answer
    if action.execution_mode == "requires_human_approval":
        return answer

    reason = action.reason or ""
    if "Human approval is required" not in reason:
        reason = (
            reason.strip()
            + " Human approval is required before execution because the risk assessment "
            "flagged approval_required=True."
        ).strip()
    updated_action = action.model_copy(
        update={"execution_mode": "requires_human_approval", "reason": reason},
    )
    return answer.model_copy(update={"proposed_action": updated_action})


def enforce_governance_and_consistency(
    answer: MultiAgentDiagnosisAnswer,
) -> MultiAgentDiagnosisAnswer:
    """Apply schema-level action safety checks after supervisor output."""

    if classify_action_governance(answer) == "invalid_missing_risk":
        note = missing_risk_block_notice()
        missing_items = list(answer.missing_items)
        if "risk assessment for proposed action" not in missing_items:
            missing_items.append("risk assessment for proposed action")
        answer = answer.model_copy(
            update={
                "status": "blocked_by_risk",
                "summary": f"{answer.summary.rstrip()}\n\n{note}",
                "proposed_action": None,
                "risk_assessment": None,
                "next_step": SupervisorNextStep.ANSWER_NOW,
                "final_answer_ready": True,
                "missing_items": missing_items,
            }
        )
    return enforce_action_approval_consistency(answer)
