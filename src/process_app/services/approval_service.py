from typing import Any

from process_app.schemas.api_approvals import ApprovalDecisionRequest, ApprovalResponse
from process_app.services.run_service import RunService

from orchestration.action_approval import (
    load_latest_approval_by_id,
    record_approval_decision_by_id,
    simulate_action_execution_by_approval_id,
)


class ApprovalService:
    def get_approval(self, approval_id: str) -> ApprovalResponse | None:
        try:
            approval = load_latest_approval_by_id(approval_id)
        except (FileNotFoundError, ValueError):
            return None
        return _approval_response(approval_id, status=approval.status, approval=_dump(approval))

    def record_decision(
        self,
        approval_id: str,
        request: ApprovalDecisionRequest,
    ) -> ApprovalResponse:
        try:
            if request.decision == "skip":
                approval = load_latest_approval_by_id(approval_id)
                response = _approval_response(
                    approval_id,
                    status=approval.status,
                    decision="skip",
                    approval=_dump(approval),
                )
            else:
                approved = request.decision == "approve"
                approval = record_approval_decision_by_id(
                    approval_id,
                    approved=approved,
                    reason=request.comment or f"App decision: {request.decision}",
                )
                execution = (
                    simulate_action_execution_by_approval_id(approval_id)
                    if approved
                    else None
                )
                response = _approval_response(
                    approval_id,
                    status=approval["status"],
                    decision=request.decision,
                    approval=approval,
                    action_execution_result=execution,
                )
        except (FileNotFoundError, ValueError):
            return ApprovalResponse(approval_id=approval_id, status="not_found", error="not_found")

        RunService().add_continuation_event(
            key="approval_id",
            value=approval_id,
            event={"type": "approval_decision", "approval_id": approval_id, "decision": request.decision},
        )
        return response


def _approval_response(
    approval_id: str,
    *,
    status: str,
    decision=None,
    approval: dict[str, Any] | None = None,
    action_execution_result: dict[str, Any] | None = None,
) -> ApprovalResponse:
    return ApprovalResponse(
        approval_id=approval_id,
        status=status,
        decision=decision,
        simulation_only=True,
        business_action_executed=False,
        production_executed=False,
        action_execution_result=action_execution_result,
        approval=approval,
    )


def _dump(value) -> dict[str, Any]:
    return value.model_dump(mode="json") if hasattr(value, "model_dump") else dict(value)
