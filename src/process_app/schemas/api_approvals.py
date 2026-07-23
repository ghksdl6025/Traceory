from typing import Any, Literal

from pydantic import BaseModel


ApprovalDecision = Literal["approve", "reject", "skip"]


class ApprovalDecisionRequest(BaseModel):
    decision: ApprovalDecision
    comment: str | None = None


class ApprovalResponse(BaseModel):
    approval_id: str
    status: str
    decision: ApprovalDecision | None = None
    simulation_only: bool = True
    business_action_executed: bool = False
    production_executed: bool = False
    action_execution_result: dict[str, Any] | None = None
    approval: dict[str, Any] | None = None
    error: str | None = None
