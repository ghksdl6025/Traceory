from typing import List, Literal, Optional

from pydantic import BaseModel

# =========================
# Output schemas
# =========================


class EvidenceItem(BaseModel):
    source_type: Literal["event_log", "process_documentation", "agent_inference"]
    source_name: str
    metric: str
    value: str
    interpretation: str


class ProcessDiagnosisAnswer(BaseModel):
    status: Literal["answered", "needs_clarification"]
    summary: str
    main_finding: str
    evidence: List[EvidenceItem]
    recommended_next_check: str
    clarification_question: Optional[str] = None
    confidence: Literal["low", "medium", "high"]
