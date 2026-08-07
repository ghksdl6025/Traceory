from fastapi import APIRouter, HTTPException

from process_app.api.errors import error_detail
from process_app.schemas.api_approvals import ApprovalDecisionRequest, ApprovalResponse
from process_app.services.approval_service import ApprovalService
from orchestration.action_approval import ApprovalDecisionConflict, ApprovalNotFoundError


router = APIRouter()


@router.get("/{approval_id}", response_model=ApprovalResponse)
def get_approval(approval_id: str) -> ApprovalResponse:
    try:
        return ApprovalService().get_approval(approval_id)
    except ApprovalNotFoundError:
        raise HTTPException(status_code=404, detail=error_detail("approval_not_found", "Approval not found"))


@router.post("/{approval_id}/decision", response_model=ApprovalResponse)
def decide_approval(
    approval_id: str,
    request: ApprovalDecisionRequest,
) -> ApprovalResponse:
    try:
        return ApprovalService().record_decision(approval_id, request)
    except ApprovalNotFoundError:
        raise HTTPException(status_code=404, detail=error_detail("approval_not_found", "Approval not found"))
    except ApprovalDecisionConflict as exc:
        raise HTTPException(
            status_code=409,
            detail=error_detail("approval_decision_conflict", str(exc)),
        ) from exc
