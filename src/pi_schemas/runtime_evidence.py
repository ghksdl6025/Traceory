from typing import Any, Literal

from pydantic import BaseModel, Field

from pi_schemas.evidence import EvidenceRef


RuntimeEvidenceOrigin = Literal[
    "process_tool",
    "process_documentation",
    "process_story",
    "custom_analysis",
    "external_web",
]


class RuntimeEvidenceRecord(BaseModel):
    reference: EvidenceRef
    origin: RuntimeEvidenceOrigin
    tool_name: str
    evidence_key: str
    payload: Any


class RuntimeEvidenceCatalog(BaseModel):
    records: list[RuntimeEvidenceRecord] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
