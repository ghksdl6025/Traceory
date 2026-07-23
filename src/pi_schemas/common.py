from typing import Literal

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

