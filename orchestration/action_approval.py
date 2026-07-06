from __future__ import annotations

from pathlib import Path
from typing import Any, Optional
from uuid import uuid4
from datetime import datetime, timezone

import json

from pi_schemas.multi_agent import (
    ApprovalRequest,
    ActionExecutionResult,
    MultiAgentDiagnosisAnswer,
    ActionProposal,
    RiskAssessment
)

from orchestration.trace_logger import append_jsonl, to_jsonable

APPROVAL_LOG_PATH = Path("logs") / "action_approvals.jsonl"
EXECUTION_LOG_PATH = Path("logs") / "simulated_action_executions.jsonl"

def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

def model_copy(obj: Any, update: dict):
    if hasattr(obj, "model_copy"):
        return obj.model_copy(update=update)
    return obj.copy(update=update)

def answer_requires_human_approval(answer: MultiAgentDiagnosisAnswer) -> bool:
    action = answer.proposed_action
    risk = answer.risk_assessment

    if action is None or risk is None:
        return False
    
    if action.action_type == "no_action":
        return False
    
    return (
        action.execution_mode == "requires_human_approval" or risk.human_approval_required is True
    )

def create_approval_request(answer: MultiAgentDiagnosisAnswer, user_input: str, path: Path = APPROVAL_LOG_PATH) -> ApprovalRequest:
    if not answer_requires_human_approval(answer):
        return ValueError("This answer does not require human approval.")
    
    approval = ApprovalRequest(
        approval_id=f"approval_{uuid4().hex[:8]}",
        trace_id=answer.execution_trace_id,
        user_input=user_input,
        action=answer.proposed_action,
        risk_assessment=answer.risk_assessment,
        status="pending",
        created_at=utc_now_iso()
    )

    append_jsonl(
        {
            "event_type": "approval_requested",
            "timestamp": utc_now_iso(),
            "approval": to_jsonable(approval)
        },
        path = path
    )

    return approval

def record_approval_decision(approval: ApprovalRequest, approved: bool, reason: str, path: Path = APPROVAL_LOG_PATH) -> ApprovalRequest:
    new_status = "approved" if approved else "rejected"

    updated = model_copy(
        approval,
        {
            "status": new_status,
            "decided_at": utc_now_iso(),
            "decision_reason": reason
        }
    )

    append_jsonl(
        {
            "event_type": "approval_decided",
            "timestamp": utc_now_iso(),
            "approval": to_jsonable(updated)
        },
        path = path
    )

    return updated

def simulated_action_executions(
        approval: ApprovalRequest, path: Path=EXECUTION_LOG_PATH
) -> ActionExecutionResult:
    if approval.status != "approved":
        result = ActionExecutionResult(
            execution_id=f"exec_{uuid4().hex[:8]}",
            approval_id=approval.approval_id,
            trace_id=approval.trace_id,
            action_type=approval.action.action_type,
            target_object=approval.action.target_object,
            status="blocked_no_approval"
            if approval.status == "pending" else "rejected",
            message=("Action execution was not simulated because approval was not granted."),
            executed_at=utc_now_iso(),
            real_execution_performed=False,
        )

        append_jsonl(
            {
                "event_type": "action_execution_blocked",
                "timestamp": utc_now_iso(),
                "result": to_jsonable(result)
            },
            path = path
        )

        return result
    
    result = ActionExecutionResult(
        execution_id=f"exec_{uuid4().hex[:8]}",
        approval_id=approval.approval_id,
        trace_id=approval.trace_id,
        action_type=approval.action.action_type,
        target_object=approval.action.target_object,
        status="simulated_completed",
        message=("Simulated execution completed. No real-world system was changed. "
                 f"Action type: {approval.action.action_type}; "
                 f"Target object: {approval.action.target_object}."),
        executed_at=utc_now_iso(),
        real_execution_performed=False,
    )

    append_jsonl(
        {
            "event_type": "action_execution_simulated",
            "timestamp": utc_now_iso(),
            "result": to_jsonable(result)
        },
        path = path
    )

    return result

def load_latest_approval_by_id(
        approval_id: str,
        path: Path = APPROVAL_LOG_PATH
) -> ApprovalRequest:
    """
    Load the latest approval state for an approval_id from the JSONL approval log.
    """

    if not path.exists():
        raise FileNotFoundError(f"Approval log not found: {path}")
    
    latest_approval = None

    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue

            record = json.loads(line)
            approval_data = record.get("approval") or {}

            if approval_data.get("approval_id") == approval_id:
                latest_approval = approval_data
    
    if latest_approval is None:
        raise ValueError(f"Approval id not found: {approval_id}")
    
    return ApprovalRequest(**latest_approval)

def create_approval_request_from_parts(
        trace_id: str,
        user_input: str,
        proposed_action: dict,
        risk_assessment: dict,
        path: Path = APPROVAL_LOG_PATH
) -> dict:
    """
    MCP-friendly approval creation.
    Receives plain dictionaries and returns a plain dictionary.
    """

    action = ActionProposal(**proposed_action)
    risk = RiskAssessment(**risk_assessment)

    approval = ApprovalRequest(
        approval_id=f"approval_{uuid4().hex[:8]}",
        trace_id=trace_id,
        user_input=user_input,
        action=action,
        risk_assessment=risk,
        status="pending",
        created_at=utc_now_iso(),
    )

    append_jsonl(
        {
            "event_type": "approval_requested",
            "timestamp": utc_now_iso(),
            "approval": to_jsonable(approval)
        },
        path = path
    )

    return to_jsonable(approval)

def record_approval_decision_by_id(approval_id: str, approved: bool, reason: str, path: Path = APPROVAL_LOG_PATH) -> dict:
    """
    MCP-friendly approval decision.
    Loads the approval by id, updates status, and appends the decision event.
    """
    approval = load_latest_approval_by_id(approval_id=approval_id, path=path)

    updated = record_approval_decision(
        approval = approval,
        approved = approved,
        reason = reason,
        path = path
    )

    return to_jsonable(updated)

def simulate_action_execution_by_approval_id(
        approval_id: str,
        approval_path: Path = APPROVAL_LOG_PATH,
        execution_path: Path = EXECUTION_LOG_PATH
) -> dict:
    """
    MCP-friendly simulated execution.
    Loads approval by id and simulates execution only if approved.
    """

    approval = load_latest_approval_by_id(
        approval_id=approval_id,
        path = approval_path
    )

    result = simulated_action_executions(
        approval = approval,
        path = execution_path
    )

    return to_jsonable(result)
