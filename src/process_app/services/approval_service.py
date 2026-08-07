from pathlib import Path
from typing import Any

from process_app.schemas.api_approvals import ApprovalDecisionRequest, ApprovalResponse
from process_app.services.run_service import RunService

from orchestration.action_approval import (
    APPROVAL_LOG_PATH,
    EXECUTION_LOG_PATH,
    apply_approval_decision_by_id,
    create_approval_request,
    load_latest_action_execution_by_approval_id,
    load_latest_approval_by_id,
)
from pi_schemas.multi_agent import ApprovalRequest, MultiAgentDiagnosisAnswer


class ApprovalService:
    def __init__(
        self,
        *,
        approval_log_path: Path | None = None,
        execution_log_path: Path | None = None,
        run_service: RunService | None = None,
    ) -> None:
        self.approval_log_path = approval_log_path or APPROVAL_LOG_PATH
        self.execution_log_path = execution_log_path or EXECUTION_LOG_PATH
        self.run_service = run_service or RunService()

    def create_request(
        self,
        *,
        answer: MultiAgentDiagnosisAnswer,
        raw_user_question: str,
    ) -> ApprovalRequest:
        return create_approval_request(
            answer,
            raw_user_question,
            path=self.approval_log_path,
        )

    def get_approval(self, approval_id: str) -> ApprovalResponse:
        approval = load_latest_approval_by_id(approval_id, path=self.approval_log_path)
        execution = (
            load_latest_action_execution_by_approval_id(
                approval_id,
                path=self.execution_log_path,
            )
            if approval.status == "approved"
            else None
        )
        decision = "approve" if approval.status == "approved" else "reject" if approval.status == "rejected" else None
        return _approval_response(
            approval_id,
            status=approval.status,
            decision=decision,
            approval=_dump(approval),
            action_execution_result=_dump(execution) if execution else None,
        )

    def record_decision(
        self,
        approval_id: str,
        request: ApprovalDecisionRequest,
    ) -> ApprovalResponse:
        approval, execution, effect = apply_approval_decision_by_id(
            approval_id,
            request.decision,
            request.comment or f"App decision: {request.decision}",
            approval_path=self.approval_log_path,
            execution_path=self.execution_log_path,
        )
        if effect in {"decision_recorded", "simulation_recovered"}:
            self.run_service.add_continuation_event(
                key="approval_id",
                value=approval_id,
                event={
                    "type": (
                        "approval_decision"
                        if effect == "decision_recorded"
                        else "approval_simulation_recovered"
                    ),
                    "approval_id": approval_id,
                    "decision": request.decision,
                },
            )
        return _approval_response(
            approval_id,
            status=approval.status,
            decision=request.decision,
            approval=_dump(approval),
            action_execution_result=_dump(execution) if execution else None,
        )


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
