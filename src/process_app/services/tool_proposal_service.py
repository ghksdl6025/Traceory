from process_app.config import settings
from process_app.schemas.api_tool_proposals import (
    ToolProposalDecisionRequest,
    ToolProposalResponse,
)
from process_app.services.run_service import RunService
from tool_registry.proposal_store import ToolProposalStore
from tool_registry.schemas import ProposalReviewDecision


class ToolProposalService:
    def __init__(self, store: ToolProposalStore | None = None) -> None:
        self.store = store or ToolProposalStore(settings.proposal_store_path)

    def get_proposal(self, proposal_id: str) -> ToolProposalResponse | None:
        try:
            proposal = self.store.get_proposal(proposal_id)
        except KeyError:
            return None
        return _proposal_response(proposal_id, status=proposal.proposal.status.value, proposal=proposal.model_dump(mode="json"))

    def record_decision(
        self,
        proposal_id: str,
        request: ToolProposalDecisionRequest,
    ) -> ToolProposalResponse:
        try:
            if request.decision == "approve":
                stored = self.store.add_review(
                    proposal_id,
                    reviewer="app_user",
                    decision=ProposalReviewDecision.APPROVE,
                    comment=request.comment or "Approved in app API.",
                )
                # Approval records intent only; generation remains a separate guarded lifecycle.
                response = _proposal_response(
                    proposal_id,
                    status="approved_pending_implementation",
                    decision="approve",
                    proposal=stored.model_dump(mode="json"),
                )
            else:
                review_decision = (
                    ProposalReviewDecision.REJECT
                    if request.decision == "reject"
                    else ProposalReviewDecision.REQUEST_REVISION
                )
                stored = self.store.add_review(
                    proposal_id,
                    reviewer="app_user",
                    decision=review_decision,
                    comment=request.comment or f"App decision: {request.decision}",
                )
                response = _proposal_response(
                    proposal_id,
                    status=stored.proposal.status.value,
                    decision=request.decision,
                    proposal=stored.model_dump(mode="json"),
                )
        except KeyError:
            return ToolProposalResponse(proposal_id=proposal_id, status="not_found", error="not_found")

        RunService().add_continuation_event(
            key="tool_proposal_id",
            value=proposal_id,
            event={"type": "tool_proposal_decision", "proposal_id": proposal_id, "decision": request.decision},
        )
        return response


def _proposal_response(
    proposal_id: str,
    *,
    status: str,
    decision=None,
    proposal: dict | None = None,
) -> ToolProposalResponse:
    validation = (proposal or {}).get("validation_report") or {}
    return ToolProposalResponse(
        proposal_id=proposal_id,
        status=status,
        decision=decision,
        validation_status="valid" if validation.get("is_valid") else None,
        sandbox_status=None,
        proposal=proposal,
    )
