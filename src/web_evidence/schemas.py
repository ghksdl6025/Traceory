from datetime import UTC, datetime
from typing import Literal, Optional, Any

from pydantic import BaseModel, Field

SourceCategory = Literal[
    "official_company",
    "regulator",
    "standards_body",
    "industry_association",
    "academic",
    "reputable_news",
    "vendor_or_consulting",
    "documentation",
    "community_forum",
    "wiki_or_encyclopedia",
    "unknown"
]

EvidenceStrength = Literal["low", "medium", "high"]
DomainRelevance = Literal["low", "medium", "high"]

class ExternalWebSearchRequest(BaseModel):
    """Backend request for external web evidence.

    This request is created from a specialist's WebEvidenceRequest.
    It is not process evidence and must remain separate from event-log evidence.
    """

    query: str
    objective: str
    reason_internal_evidence_is_insufficient: str
    required_source_type: Optional[str] = None
    max_results: int = 5


class ExternalWebEvidenceItem(BaseModel):
    """One external web evidence item with proof."""

    source_type: Literal["external_web"] = "external_web"
    title: str
    url: str
    snippet: str
    source_name: Optional[str] = None
    retrieved_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat()
    )
    proof: str
    citation_label: Optional[str] = None

    source_category: SourceCategory ="unknown"
    domain_relevance: DomainRelevance="medium"
    evidence_strength: EvidenceStrength = "medium"
    should_use_as_evidence: bool = True
    limitations: list[str] = Field(default_factory=list)
    
class ExternalWebEvidenceResult(BaseModel):
    """Result returned by a web evidence provider."""

    request: ExternalWebSearchRequest
    items: list[ExternalWebEvidenceItem] = Field(default_factory=list)
    provider_name: str
    status: Literal["completed", "no_results", "failed"]
    error: Optional[str] = None
    provider_metadata: dict[str, Any] = Field(default_factory=dict)