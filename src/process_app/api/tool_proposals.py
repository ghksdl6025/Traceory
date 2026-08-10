from fastapi import APIRouter, HTTPException

from process_app.api.errors import error_detail
from process_app.schemas.api_tool_proposals import (
    ToolProposalDecisionRequest,
    ToolProposalResponse,
)
from process_app.services.tool_proposal_service import (
    ToolProposalDecisionConflict,
    ToolProposalNotFound,
    ToolProposalNotReviewable,
    ToolProposalService,
)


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
    try:
        return ToolProposalService().record_decision(proposal_id, request)
    except ToolProposalNotFound:
        raise HTTPException(status_code=404, detail=error_detail("tool_proposal_not_found", "Tool proposal not found"))
    except ToolProposalDecisionConflict:
        raise HTTPException(
            status_code=409,
            detail=error_detail(
                "tool_proposal_decision_conflict",
                "This proposal already has a conflicting terminal decision.",
            ),
        )
    except ToolProposalNotReviewable:
        raise HTTPException(
            status_code=409,
            detail=error_detail(
                "tool_proposal_not_reviewable",
                "This proposal cannot be accepted until its validation issues are resolved.",
            ),
        )
