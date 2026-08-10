from threading import RLock

from process_app.config import settings
from process_app.schemas.api_tool_proposals import (
    ToolProposalDecision,
    ToolProposalDecisionRequest,
    ToolProposalResponse,
)
from process_app.services.run_service import RunService
from tool_registry.proposal_store import ToolProposalStore
from tool_registry.schemas import (
    ProposalReviewDecision,
    StoredToolProposal,
    ToolProposalStatus,
)


_review_lock = RLock()


class ToolProposalNotFound(KeyError):
    pass


class ToolProposalDecisionConflict(ValueError):
    pass


class ToolProposalNotReviewable(ValueError):
    pass


class ToolProposalService:
    def __init__(
        self,
        store: ToolProposalStore | None = None,
        run_service: RunService | None = None,
    ) -> None:
        self.store = store or ToolProposalStore(settings.proposal_store_path)
        self.run_service = run_service or RunService()

    def get_proposal(self, proposal_id: str) -> ToolProposalResponse | None:
        try:
            proposal = self.store.get_proposal(proposal_id)
        except KeyError:
            return None
        return _proposal_response(proposal)

    def record_decision(
        self,
        proposal_id: str,
        request: ToolProposalDecisionRequest,
    ) -> ToolProposalResponse:
        with _review_lock:
            try:
                current = self.store.get_proposal(proposal_id)
            except KeyError as exc:
                raise ToolProposalNotFound(proposal_id) from exc

            status = current.proposal.status
            decision = request.decision

            if status == ToolProposalStatus.REGISTERED:
                raise ToolProposalDecisionConflict("Registered proposals are read-only.")
            if decision == "skip":
                if status in {ToolProposalStatus.APPROVED, ToolProposalStatus.REJECTED}:
                    raise ToolProposalDecisionConflict("Terminal proposals cannot be skipped.")
                return _proposal_response(current, decision="skip")
            if (status, decision) in {
                (ToolProposalStatus.APPROVED, "approve"),
                (ToolProposalStatus.REJECTED, "reject"),
            }:
                return _proposal_response(current, decision=decision)
            if status in {ToolProposalStatus.APPROVED, ToolProposalStatus.REJECTED}:
                raise ToolProposalDecisionConflict("The proposal already has a terminal decision.")
            if decision == "approve" and (
                status != ToolProposalStatus.PROPOSED
                or not current.validation_report
                or current.validation_report.get("is_valid") is not True
            ):
                raise ToolProposalNotReviewable(
                    "This proposal cannot be accepted until its validation issues are resolved."
                )

            review_decision = (
                ProposalReviewDecision.APPROVE
                if decision == "approve"
                else ProposalReviewDecision.REJECT
            )
            stored = self.store.add_review(
                proposal_id,
                reviewer="app_user",
                decision=review_decision,
                comment=request.comment or f"App decision: {decision}",
            )
            self.run_service.add_continuation_event(
                key="tool_proposal_id",
                value=proposal_id,
                event={
                    "type": "tool_proposal_review",
                    "proposal_id": proposal_id,
                    "decision": decision,
                    "status": stored.proposal.status.value,
                },
            )
            return _proposal_response(stored, decision=decision)


def _proposal_response(
    proposal: StoredToolProposal,
    *,
    decision: ToolProposalDecision | None = None,
) -> ToolProposalResponse:
    if decision is None:
        if proposal.proposal.status == ToolProposalStatus.APPROVED:
            decision = "approve"
        elif proposal.proposal.status == ToolProposalStatus.REJECTED:
            decision = "reject"
    validation = proposal.validation_report
    return ToolProposalResponse(
        proposal_id=proposal.proposal_id,
        status=proposal.proposal.status.value,
        decision=decision,
        validation_status=(
            "valid" if validation.get("is_valid") is True else "invalid"
        ) if validation is not None else None,
        generated_tool_id=None,
        sandbox_status=None,
        proposal=proposal,
    )
