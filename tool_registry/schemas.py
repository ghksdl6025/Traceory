from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field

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