from typing import Any

from pydantic import BaseModel, Field

from orchestration.followup_routes import FollowUpRouteResult
from pi_schemas.multi_agent import (
    ActionExecutionResult,
    ApprovalRequest,
    MultiAgentDiagnosisAnswer,
)
from web_evidence.schemas import ExternalWebEvidenceResult


class FinalAnswerEvidenceContext(BaseModel):
    initial_answer: MultiAgentDiagnosisAnswer
    followup_result: FollowUpRouteResult | None = None
    external_web_evidence: ExternalWebEvidenceResult | None = None
    event_log_evidence: dict[str, Any] | None = None
    approval_request: ApprovalRequest | None = None
    action_execution_result: ActionExecutionResult | None = None
    evidence_types_available: list[str] = Field(default_factory=list)
    ready_for_final_answer: bool = False
    missing_items: list[str] = Field(default_factory=list)


def build_final_answer_evidence_context(
    *,
    initial_answer: MultiAgentDiagnosisAnswer,
    followup_result: FollowUpRouteResult | None = None,
) -> FinalAnswerEvidenceContext:
    external_web_evidence = _extract_external_web_evidence(followup_result)
    event_log_evidence = _extract_event_log_evidence(followup_result)

    evidence_types_available: list[str] = []

    if external_web_evidence and external_web_evidence.items:
        evidence_types_available.append("external_web")
    if event_log_evidence:
        evidence_types_available.append("event_log")

    ready_for_final_answer = (
        initial_answer.final_answer_ready
        or bool(external_web_evidence and external_web_evidence.items)
        or bool(event_log_evidence)
    )

    missing_items = []

    if not ready_for_final_answer:
        missing_items.extend(initial_answer.missing_items)

    return FinalAnswerEvidenceContext(
        initial_answer=initial_answer,
        followup_result=followup_result,
        external_web_evidence=external_web_evidence,
        event_log_evidence=event_log_evidence,
        evidence_types_available=evidence_types_available,
        ready_for_final_answer=ready_for_final_answer,
        missing_items=missing_items,
    )


def _extract_external_web_evidence(
    followup_result: FollowUpRouteResult | None,
) -> ExternalWebEvidenceResult | None:
    if followup_result is None:
        return None

    raw_result: Any = followup_result.metadata.get("web_evidence_result")

    if raw_result is None:
        return None

    return ExternalWebEvidenceResult.model_validate(raw_result)


def _extract_event_log_evidence(
    followup_result: FollowUpRouteResult | None,
) -> dict[str, Any] | None:
    if followup_result is None:
        return None
    raw_result = followup_result.metadata.get("custom_execution_result")
    if not isinstance(raw_result, dict):
        return None
    if raw_result.get("evidence_type") != "event_log":
        return None
    return raw_result
