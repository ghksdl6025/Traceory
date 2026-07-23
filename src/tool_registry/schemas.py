import re
from enum import Enum
from typing import Any, Optional
from datetime import UTC, datetime
from pydantic import BaseModel, Field, field_validator

class EvidenceType(str, Enum):
    """Evidence categories used by registred tools."""
    EVENT_LOG = "event_log"
    PROCESS_DOCUMENTATION = "process_documentation"
    EXTERNAL_WEB = "external_web"
    AGENT_INFERENCE = "agent_inference"

class ApprovalRequirement(str, Enum):
    """Whether a tool requires approval before execution."""
    NONE = "none"
    HUMAN_REQUIRED = "human_required"
    SIMULATION_ONLY = "simulation_only"

class ToolSafetyLevel(str, Enum):
    """Safety category for registered backend tools."""
    READ_ONLY = "read_only"
    PROPOSES_ACTION = "proposes_action"
    EXECUTION_LIKE = "execution_like"

class ToolSpec(BaseModel):
    """Machine-readable metadata for a controlled backend tool."""

    name: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    required_evidence: list[EvidenceType] = Field(default_factory=list)
    approval_requirement: ApprovalRequirement = ApprovalRequirement.NONE
    safety_level: ToolSafetyLevel = ToolSafetyLevel.READ_ONLY
    safety_constraints: list[str] = Field(default_factory=list)
    is_enabled: bool = True

class ToolCallRecord(BaseModel):
    """Audit-friendly result envelope for a registry tool call."""

    tool_name: str
    arguments: dict[str, Any]
    status: str
    result: Optional[Any] = None
    error: Optional[str] = None

TOOL_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9_]+$")

class ToolProposalStatus(str, Enum):
    PROPOSED = "proposed"
    NEEDS_REVISION = "needs_revision"
    APPROVED = "approved"
    REJECTED = "rejected"
    REGISTERED = "registered"

class ProposedToolTestCase(BaseModel):
    """A required sample test case for a proposed analysis tool."""

    name: str = Field(min_length=1)
    input: dict[str, Any]
    expected_output_description: str = Field(min_length=1)

class ProposedAnalysisToolSpec(BaseModel):
    """Specification for a proposed process analysis tool.

    This is a proposal. It is not executable code and must not be registered automatically."""

    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    method_basis: str = Field(min_length=1)
    source_references: list[str] = Field(default_factory=list)

    input_schema: dict[str, Any]
    output_schema: dict[str, Any]

    required_evidence: list[EvidenceType] = Field(default_factory=list)
    approval_requirement: ApprovalRequirement = ApprovalRequirement.NONE
    safety_level: ToolSafetyLevel = ToolSafetyLevel.READ_ONLY
    safety_constraints: list[str] = Field(default_factory=list)

    pseudo_code: Optional[str] = None
    implementation_notes: Optional[str] = None
    test_cases: list[ProposedToolTestCase] = Field(default_factory=list)

    proposed_by: str = "agent"
    status: ToolProposalStatus = ToolProposalStatus.PROPOSED

    @field_validator("name")
    @classmethod
    def validate_tool_name(cls, value: str) -> str:
        if not TOOL_NAME_PATTERN.match(value):
            raise ValueError(
                "Tool name must be snake_case and start with a lowercase letter."
            )
        return value

class ProposalReviewDecision(str, Enum):
    APPROVE = "approve"
    REJECT = "reject"
    REQUEST_REVISION = "request_revision"

class ToolProposalReview(BaseModel):
    """Human review decision for a proposed analysis tool."""

    reviewer: str = Field(min_length=1)
    decision: ProposalReviewDecision
    comment: str = Field(min_length=1)
    reviewed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

class StoredToolProposal(BaseModel):
    """Stored proposal with validation and review metadata."""
    proposal_id: str
    proposal: ProposedAnalysisToolSpec
    validation_report: dict[str, Any] | None = None
    reviews: list[ToolProposalReview] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
