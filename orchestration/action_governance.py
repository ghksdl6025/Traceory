from __future__ import annotations

import re
from typing import Optional

from pi_schemas.multi_agent import (
    ActionProposal,
    MultiAgentDiagnosisAnswer,
)


def _model_copy(obj, update: dict):
    """
    Pydantic v2/v1 compatible copy helper.
    """
    if hasattr(obj, "model_copy"):
        return obj.model_copy(update=update)

    return obj.copy(update=update)


def enforce_action_approval_consistency(
    answer: MultiAgentDiagnosisAnswer,
) -> MultiAgentDiagnosisAnswer:
    """
    If a non-trivial operational action is proposed and the risk assessment
    requires human approval, the action execution mode must also reflect that.
    """

    action = answer.proposed_action
    risk = answer.risk_assessment

    if action is None or risk is None:
        return answer

    if action.action_type == "no_action":
        return answer

    if risk.human_approval_required and action.execution_mode != "requires_human_approval":
        updated_reason = action.reason or ""

        if "Human approval is required" not in updated_reason:
            updated_reason = (
                updated_reason.strip()
                + " Human approval is required before execution because the risk assessment flagged approval_required=True."
            ).strip()

        updated_action = _model_copy(
            action,
            {
                "execution_mode": "requires_human_approval",
                "reason": updated_reason,
            },
        )

        return _model_copy(answer, {"proposed_action": updated_action})

    return answer


def extract_waiting_hours(text: str) -> Optional[float]:
    """
    Extract a waiting time such as 39h or 39.0h from text.
    """
    match = re.search(r"(\d+(?:\.\d+)?)\s*h", text, flags=re.IGNORECASE)
    if not match:
        return None

    return float(match.group(1))


def extract_hour_range(text: str) -> Optional[tuple[float, float]]:
    """
    Extract an SLA range such as 24-48h, 24–48h, or 24-48 hours.
    """
    match = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)\s*(?:h|hour|hours)",
        text,
        flags=re.IGNORECASE,
    )

    if not match:
        return None

    return float(match.group(1)), float(match.group(2))


def enforce_basic_sla_wording_consistency(
    answer: MultiAgentDiagnosisAnswer,
) -> MultiAgentDiagnosisAnswer:
    """
    Very small MVP guardrail:
    If the answer says a waiting time is above/exceeds a range,
    but the number is actually inside the range, soften the wording.
    """

    summary = answer.summary or ""
    policy_finding = answer.policy_finding or ""
    process_finding = answer.process_finding or ""

    combined = " ".join([summary, process_finding, policy_finding])

    waiting_hours = extract_waiting_hours(combined)
    hour_range = extract_hour_range(combined)

    if waiting_hours is None or hour_range is None:
        return answer

    lower, upper = hour_range

    if lower <= waiting_hours <= upper:
        corrected_summary = summary

        problematic_phrases = [
            "which is above the normal 24-48h shipment window",
            "which is above the normal 24–48h shipment window",
            "which exceeds the normal 24-48h shipment window",
            "which exceeds the normal 24–48h shipment window",
            "which exceeds the documented 24-48 hour shipment target",
            "which exceeds the documented 24–48 hour shipment target",
            "so this step is over the expected window",
            "so this step is outside the expected window",
        ]

        replacement = (
            "which is within the normal 24-48h shipment window, "
            "but still appears to be the largest observed waiting-time bottleneck"
        )

        for phrase in problematic_phrases:
            corrected_summary = corrected_summary.replace(phrase, replacement)

        return _model_copy(answer, {"summary": corrected_summary})

    return answer


def extract_approval_waiting_hours(text: str) -> Optional[float]:
    patterns = [
        r"create order\s*->\s*approve order[^\d]*(\d+(?:\.\d+)?)\s*h",
        r"(\d+(?:\.\d+)?)\s*hours?\s+before approval",
        r"(\d+(?:\.\d+)?)\s*hours?\s+waiting into approval",
        r"(\d+(?:\.\d+)?)\s*hours?\s+into approval",
        r"pre-approval waiting[^\d]*(\d+(?:\.\d+)?)\s*hours?",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return float(match.group(1))
    return None


def extract_approval_sla_hours(text: str) -> Optional[float]:
    patterns = [
        r"(?:approved within|approval should happen within)\s+(\d+(?:\.\d+)?)\s*hours?",
        r"(\d+(?:\.\d+)?)\s*-\s*hour approval sla",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return float(match.group(1))
    return None


def enforce_approval_sla_consistency(
    answer: MultiAgentDiagnosisAnswer,
) -> MultiAgentDiagnosisAnswer:
    summary = answer.summary or ""
    combined = " ".join(
        [
            summary,
            answer.process_finding or "",
            answer.policy_finding or "",
        ]
    )

    approval_wait = extract_approval_waiting_hours(combined)
    approval_sla = extract_approval_sla_hours(combined)

    if approval_wait is None or approval_sla is None or approval_wait > approval_sla:
        return answer

    summary_lower = summary.lower()
    if "approval" not in summary_lower or not (
        "too long" in summary_lower or "slow" in summary_lower
    ):
        return answer

    corrected_summary = (
        f"No, the approval step itself does not exceed the documented SLA: "
        f"Create Order -> Approve Order averages {approval_wait:.1f}h, "
        f"which is within the {approval_sla:.0f}h approval target. "
        "The larger bottleneck is after approval, in the Approve Order -> Ship Goods transition."
    )
    return _model_copy(answer, {"summary": corrected_summary})


def enforce_governance_and_consistency(
    answer: MultiAgentDiagnosisAnswer,
) -> MultiAgentDiagnosisAnswer:
    """
    Apply deterministic post-processing checks after the LLM supervisor output.
    """

    answer = enforce_action_approval_consistency(answer)
    answer = enforce_basic_sla_wording_consistency(answer)
    answer = enforce_approval_sla_consistency(answer)

    return answer
