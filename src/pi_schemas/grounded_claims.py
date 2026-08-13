from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


GroundedClaimKind = Literal["fact", "inference", "recommendation", "limitation"]
GroundedClaimScope = Literal[
    "current_process",
    "documented_policy",
    "external_context",
    "user_confirmation",
    "cross_source_synthesis",
    "none",
]
GroundingIssueSeverity = Literal["error", "warning"]
GroundingIssueCode = Literal[
    "unknown_evidence_id",
    "scope_not_supported",
    "unsupported_number",
    "unsupported_relationship",
    "empty_catalog",
]
GroundingResolutionMode = Literal["grounded", "degraded", "insufficient_evidence"]
GroundingFailureCode = Literal[
    "structured_output_invalid",
    "empty_claim_set",
    "claim_limit_exceeded",
    "validation_failed",
    "provider_failure",
    "no_substantive_claims",
]

_GROUNDING_OUTCOME_PREFIX = "grounding_outcome="
_GROUNDING_FAILURE_PREFIX = "grounding_failure="


def grounding_outcome_note(mode: GroundingResolutionMode) -> str:
    return f"{_GROUNDING_OUTCOME_PREFIX}{mode}"


def grounding_failure_note(code: GroundingFailureCode) -> str:
    return f"{_GROUNDING_FAILURE_PREFIX}{code}"


def grounding_outcome_from_notes(notes: list[str]) -> GroundingResolutionMode | None:
    for note in notes:
        if note.startswith(_GROUNDING_OUTCOME_PREFIX):
            value = note.removeprefix(_GROUNDING_OUTCOME_PREFIX)
            if value in {"grounded", "degraded", "insufficient_evidence"}:
                return value
    return None


class GroundedClaim(BaseModel):
    claim_id: str
    kind: GroundedClaimKind
    scope: GroundedClaimScope
    text: str
    evidence_ids: list[str]

    @field_validator("claim_id", "text")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Value must not be empty.")
        return value

    @field_validator("evidence_ids", mode="before")
    @classmethod
    def normalize_evidence_ids(cls, value: list[str]) -> list[str]:
        normalized: list[str] = []
        for evidence_id in value:
            if not isinstance(evidence_id, str):
                raise ValueError("Evidence IDs must be strings.")
            evidence_id = evidence_id.strip()
            if evidence_id and evidence_id not in normalized:
                normalized.append(evidence_id)
        return normalized

    @model_validator(mode="after")
    def validate_kind_scope_contract(self) -> "GroundedClaim":
        if self.kind == "limitation":
            if self.scope != "none" or self.evidence_ids:
                raise ValueError("Limitations require scope none and no evidence IDs.")
        elif self.scope == "none" or not self.evidence_ids:
            raise ValueError("Grounded claims require a supported scope and evidence IDs.")
        return self


class GroundedClaimSet(BaseModel):
    claims: list[GroundedClaim]

    @model_validator(mode="after")
    def validate_unique_claim_ids(self) -> "GroundedClaimSet":
        claim_ids = [claim.claim_id for claim in self.claims]
        if len(claim_ids) != len(set(claim_ids)):
            raise ValueError("Claim IDs must be unique within a claim set.")
        return self


class GroundingIssue(BaseModel):
    severity: GroundingIssueSeverity
    code: GroundingIssueCode
    claim_id: str
    message: str
    evidence_ids: list[str] = Field(default_factory=list)
    unsupported_numbers: list[str] = Field(default_factory=list)


class GroundingValidationResult(BaseModel):
    is_valid: bool
    issues: list[GroundingIssue] = Field(default_factory=list)
    accepted_claim_ids: list[str] = Field(default_factory=list)
    rejected_claim_ids: list[str] = Field(default_factory=list)
