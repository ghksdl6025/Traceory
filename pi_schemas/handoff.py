from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class HandoffSpecialistAnswer(BaseModel):
    status: Literal["answered", "needs_clarification"]
    specialist_type: Literal["policy", "risk", "action", "process"]
    summary: str
    finding: str
    evidence_used: List[str] = Field(default_factory=list)
    recommended_next_step: Optional[str] = None
    confidence: Literal["low", "medium", "high"] = "medium"


class HandoffTriageResult(BaseModel):
    status: Literal["triaged", "not_routed", "needs_clarification"]
    selected_specialist: Literal["policy", "risk", "action", "process", "none"]
    reason: str
