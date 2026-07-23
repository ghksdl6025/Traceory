from pi_schemas.multi_agent import MultiAgentDiagnosisAnswer


def _model_copy(obj, update: dict):
    if hasattr(obj, "model_copy"):
        return obj.model_copy(update=update)
    return obj.copy(update=update)


def enforce_action_approval_consistency(
    answer: MultiAgentDiagnosisAnswer,
) -> MultiAgentDiagnosisAnswer:
    """Require approval mode when risk screening requires human approval."""

    action = answer.proposed_action
    risk = answer.risk_assessment
    if action is None or risk is None or action.action_type == "no_action":
        return answer
    if not risk.human_approval_required or action.execution_mode == "requires_human_approval":
        return answer

    reason = action.reason or ""
    if "Human approval is required" not in reason:
        reason = (
            reason.strip()
            + " Human approval is required before execution because the risk assessment "
            "flagged approval_required=True."
        ).strip()
    updated_action = _model_copy(
        action,
        {"execution_mode": "requires_human_approval", "reason": reason},
    )
    return _model_copy(answer, {"proposed_action": updated_action})


def enforce_governance_and_consistency(
    answer: MultiAgentDiagnosisAnswer,
) -> MultiAgentDiagnosisAnswer:
    """Apply schema-level action safety checks after supervisor output."""

    return enforce_action_approval_consistency(answer)
