from typing import Literal

from pydantic import BaseModel

from tool_registry.schemas import StoredToolProposal


ToolProposalDecision = Literal["approve", "reject", "skip"]
ToolProposalApiStatus = Literal[
    "proposed",
    "needs_revision",
    "approved",
    "rejected",
    "registered",
]


class ToolProposalDecisionRequest(BaseModel):
    decision: ToolProposalDecision
    comment: str | None = None


class ToolProposalResponse(BaseModel):
    proposal_id: str
    status: ToolProposalApiStatus
    decision: ToolProposalDecision | None = None
    generated_tool_id: str | None = None
    validation_status: Literal["valid", "invalid"] | None = None
    sandbox_status: str | None = None
    proposal: StoredToolProposal | None = None
    error: str | None = None
