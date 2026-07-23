from fastapi import APIRouter, HTTPException

from process_app.api.errors import error_detail
from process_app.schemas.api_approvals import ApprovalDecisionRequest, ApprovalResponse
from process_app.services.approval_service import ApprovalService


router = APIRouter()


@router.get("/{approval_id}", response_model=ApprovalResponse)
def get_approval(approval_id: str) -> ApprovalResponse:
    response = ApprovalService().get_approval(approval_id)
    if response is None:
        raise HTTPException(status_code=404, detail=error_detail("approval_not_found", "Approval not found"))
    return response


@router.post("/{approval_id}/decision", response_model=ApprovalResponse)
def decide_approval(
    approval_id: str,
    request: ApprovalDecisionRequest,
) -> ApprovalResponse:
    response = ApprovalService().record_decision(approval_id, request)
    if response.error == "not_found":
        raise HTTPException(status_code=404, detail=error_detail("approval_not_found", "Approval not found"))
    return response
