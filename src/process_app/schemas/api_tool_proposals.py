from typing import Any, Literal

from pydantic import BaseModel


ToolProposalDecision = Literal["approve", "reject", "skip"]


class ToolProposalDecisionRequest(BaseModel):
    decision: ToolProposalDecision
    comment: str | None = None


class ToolProposalResponse(BaseModel):
    proposal_id: str
    status: str
    decision: ToolProposalDecision | None = None
    generated_tool_id: str | None = None
    validation_status: str | None = None
    sandbox_status: str | None = None
    proposal: dict[str, Any] | None = None
    error: str | None = None
