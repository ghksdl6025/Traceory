from fastapi import APIRouter, HTTPException

from process_app.api.errors import error_detail
from process_app.schemas.api_tool_proposals import (
    ToolProposalDecisionRequest,
    ToolProposalResponse,
)
from process_app.services.tool_proposal_service import ToolProposalService


router = APIRouter()


@router.get("/{proposal_id}", response_model=ToolProposalResponse)
def get_tool_proposal(proposal_id: str) -> ToolProposalResponse:
    response = ToolProposalService().get_proposal(proposal_id)
    if response is None:
        raise HTTPException(status_code=404, detail=error_detail("tool_proposal_not_found", "Tool proposal not found"))
    return response


@router.post("/{proposal_id}/decision", response_model=ToolProposalResponse)
def decide_tool_proposal(
    proposal_id: str,
    request: ToolProposalDecisionRequest,
) -> ToolProposalResponse:
    response = ToolProposalService().record_decision(proposal_id, request)
    if response.error == "not_found":
        raise HTTPException(status_code=404, detail=error_detail("tool_proposal_not_found", "Tool proposal not found"))
    return response
