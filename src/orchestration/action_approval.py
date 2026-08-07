from __future__ import annotations

from pathlib import Path
from threading import RLock
from typing import Literal
from uuid import uuid4

import json

from pi_schemas.multi_agent import (
    ApprovalRequest,
    ActionExecutionResult,
    MultiAgentDiagnosisAnswer,
)

from orchestration.trace_logger import append_jsonl, to_jsonable, utc_now_iso
from orchestration.action_governance import (
    MissingRiskAssessmentError,
    classify_action_governance,
)

APPROVAL_LOG_PATH = Path("logs") / "action_approvals.jsonl"
EXECUTION_LOG_PATH = Path("logs") / "simulated_action_executions.jsonl"
_APPROVAL_LOCK = RLock()


class ApprovalDecisionConflict(ValueError):
    pass


class ApprovalNotFoundError(LookupError):
    pass

def answer_requires_human_approval(answer: MultiAgentDiagnosisAnswer) -> bool:
    classification = classify_action_governance(answer)
    if classification == "invalid_missing_risk":
        raise MissingRiskAssessmentError(
            "A proposed action requires a risk assessment before approval can be evaluated."
        )
    return classification == "approval_required"

def create_approval_request(answer: MultiAgentDiagnosisAnswer, user_input: str, path: Path = APPROVAL_LOG_PATH) -> ApprovalRequest:
    if not answer_requires_human_approval(answer):
        raise ValueError("This answer does not require human approval.")
    
    approval = ApprovalRequest(
        approval_id=f"approval_{uuid4().hex[:8]}",
        trace_id=answer.execution_trace_id,
        user_input=user_input,
        action=answer.proposed_action,
        risk_assessment=answer.risk_assessment,
        status="pending",
        created_at=utc_now_iso()
    )

    with _APPROVAL_LOCK:
        append_jsonl(
            {
                "event_type": "approval_requested",
                "timestamp": utc_now_iso(),
                "approval": to_jsonable(approval)
            },
            path=path,
        )

    return approval

def record_approval_decision(approval: ApprovalRequest, approved: bool, reason: str, path: Path = APPROVAL_LOG_PATH) -> ApprovalRequest:
    with _APPROVAL_LOCK:
        try:
            current = load_latest_approval_by_id(approval.approval_id, path=path)
        except ApprovalNotFoundError:
            current = approval

        requested_status = "approved" if approved else "rejected"
        if current.status == requested_status:
            return current
        if current.status != "pending":
            raise ApprovalDecisionConflict(
                f"Approval has already been {current.status} and cannot be {requested_status}."
            )

        updated = current.model_copy(
            update={
                "status": requested_status,
                "decided_at": utc_now_iso(),
                "decision_reason": reason,
            }
        )
        append_jsonl(
            {
                "event_type": "approval_decided",
                "timestamp": utc_now_iso(),
                "approval": to_jsonable(updated),
            },
            path=path,
        )
        return updated

def simulated_action_executions(
        approval: ApprovalRequest, path: Path=EXECUTION_LOG_PATH
) -> ActionExecutionResult:
    with _APPROVAL_LOCK:
        existing = load_latest_action_execution_by_approval_id(
            approval.approval_id,
            path=path,
        )
        reusable_statuses = {
            "approved": {"simulated_completed", "failed"},
            "pending": {"blocked_no_approval"},
            "rejected": {"rejected"},
        }[approval.status]
        if existing is not None and existing.status in reusable_statuses:
            return existing

        if approval.status != "approved":
            result = ActionExecutionResult(
                execution_id=f"exec_{uuid4().hex[:8]}",
                approval_id=approval.approval_id,
                trace_id=approval.trace_id,
                action_type=approval.action.action_type,
                target_object=approval.action.target_object,
                status="blocked_no_approval" if approval.status == "pending" else "rejected",
                message="Action execution was not simulated because approval was not granted.",
                executed_at=utc_now_iso(),
                real_execution_performed=False,
            )
            event_type = "action_execution_blocked"
        else:
            result = ActionExecutionResult(
                execution_id=f"exec_{uuid4().hex[:8]}",
                approval_id=approval.approval_id,
                trace_id=approval.trace_id,
                action_type=approval.action.action_type,
                target_object=approval.action.target_object,
                status="simulated_completed",
                message=(
                    "Simulated execution completed. No real-world system was changed. "
                    f"Action type: {approval.action.action_type}; "
                    f"Target object: {approval.action.target_object}."
                ),
                executed_at=utc_now_iso(),
                real_execution_performed=False,
            )
            event_type = "action_execution_simulated"

        append_jsonl(
            {
                "event_type": event_type,
                "timestamp": utc_now_iso(),
                "result": to_jsonable(result),
            },
            path=path,
        )
        return result

def load_latest_approval_by_id(
        approval_id: str,
        path: Path = APPROVAL_LOG_PATH
) -> ApprovalRequest:
    """
    Load the latest approval state for an approval_id from the JSONL approval log.
    """

    with _APPROVAL_LOCK:
        if not path.exists():
            raise ApprovalNotFoundError(f"Approval id not found: {approval_id}")

        latest_approval = None
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                try:
                    record = json.loads(line)
                except (json.JSONDecodeError, TypeError):
                    continue
                approval_data = record.get("approval") or {}
                if approval_data.get("approval_id") == approval_id:
                    latest_approval = approval_data

        if latest_approval is None:
            raise ApprovalNotFoundError(f"Approval id not found: {approval_id}")
        try:
            return ApprovalRequest.model_validate(latest_approval)
        except ValueError as exc:
            raise ApprovalNotFoundError(f"Approval id not found: {approval_id}") from exc


def load_latest_action_execution_by_approval_id(
    approval_id: str,
    path: Path = EXECUTION_LOG_PATH,
) -> ActionExecutionResult | None:
    with _APPROVAL_LOCK:
        if not path.exists():
            return None
        latest_result = None
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                try:
                    record = json.loads(line)
                    result = record.get("result") or {}
                    if result.get("approval_id") == approval_id:
                        latest_result = ActionExecutionResult.model_validate(result)
                except (json.JSONDecodeError, TypeError, ValueError):
                    continue
        return latest_result

def apply_approval_decision_by_id(
    approval_id: str,
    decision: Literal["approve", "reject", "skip"],
    reason: str,
    *,
    approval_path: Path = APPROVAL_LOG_PATH,
    execution_path: Path = EXECUTION_LOG_PATH,
) -> tuple[
    ApprovalRequest,
    ActionExecutionResult | None,
    Literal["decision_recorded", "simulation_recovered", "replay", "skipped"],
]:
    with _APPROVAL_LOCK:
        approval = load_latest_approval_by_id(approval_id, path=approval_path)
        if decision == "skip":
            if approval.status != "pending":
                raise ApprovalDecisionConflict(
                    "Approval has already been decided and cannot be skipped."
                )
            return approval, None, "skipped"

        approved = decision == "approve"
        was_pending = approval.status == "pending"
        existing_execution = load_latest_action_execution_by_approval_id(
            approval_id,
            path=execution_path,
        )
        had_approved_execution = existing_execution is not None and existing_execution.status in {
            "simulated_completed",
            "failed",
        }
        updated = record_approval_decision(
            approval,
            approved=approved,
            reason=reason,
            path=approval_path,
        )
        execution = (
            simulated_action_executions(updated, path=execution_path)
            if approved
            else None
        )
        if was_pending:
            effect = "decision_recorded"
        elif approved and not had_approved_execution:
            effect = "simulation_recovered"
        else:
            effect = "replay"
        return updated, execution, effect
