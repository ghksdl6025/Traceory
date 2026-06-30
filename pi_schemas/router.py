from typing import Literal, Optional

from pydantic import BaseModel

RouteType = Literal[
    "main_process_improvement",
    "specialist_handoff",
    "needs_clarification",
]

SpecialistType = Literal[
    "policy",
    "risk",
    "action",
    "process",
]


class RouteDecision(BaseModel):
    route: RouteType
    specialist_type: Optional[SpecialistType] = None
    reason: str
    confidence: Literal["low", "medium", "high"] = "medium"
