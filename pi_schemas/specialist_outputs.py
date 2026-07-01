from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from tool_registry.schemas import ProposedAnalysisToolSpec


class SpecialistStatus(str, Enum):
    COMPLETED = "completed"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    NEEDS_CLARIFICATION = "needs_clarification"
    NEEDS_NEW_TOOL = "needs_new_tool"
    NEEDS_WEB_EVIDENCE = "needs_web_evidence"


class EvidenceSourceType(str, Enum):
    EVENT_LOG = "event_log"
    PROCESS_DOCUMENTATION = "process_documentation"
    EXTERNAL_WEB = "external_web"
    AGENT_INFERENCE = "agent_inference"


class EvidenceReference(BaseModel):
    source_type: EvidenceSourceType
    source_name: str
    summary: str
    value: Optional[str] = None
    provenance: Optional[str] = None


class ToolGapAssessment(BaseModel):
    is_tool_gap: bool = False
    missing_capability: Optional[str] = None
    why_existing_tools_are_insufficient: Optional[str] = None
    proposed_tool_spec: Optional[ProposedAnalysisToolSpec] = None


class WebEvidenceRequest(BaseModel):
    needs_web_evidence: bool = False
    search_objective: Optional[str] = None
    why_internal_evidence_is_insufficient: Optional[str] = None
    required_source_type: Optional[str] = None


class ClarificationRequest(BaseModel):
    needs_clarification: bool = False
    question: Optional[str] = None
    reason: Optional[str] = None


class ProcessAnalystResult(BaseModel):
    """Specialist output for event-log/process analysis only."""

    status: SpecialistStatus
    summary: str
    process_findings: list[str] = Field(default_factory=list)
    evidence: list[EvidenceReference] = Field(default_factory=list)
    tool_gap: ToolGapAssessment = Field(default_factory=ToolGapAssessment)
    clarification_request: ClarificationRequest = Field(default_factory=ClarificationRequest)
    confidence: str = "medium"


class PolicyRagResult(BaseModel):
    """Specialist output for policy/documentation evidence only."""

    status: SpecialistStatus
    summary: str
    policy_findings: list[str] = Field(default_factory=list)
    evidence: list[EvidenceReference] = Field(default_factory=list)
    web_evidence_request: WebEvidenceRequest = Field(default_factory=WebEvidenceRequest)
    clarification_request: ClarificationRequest = Field(default_factory=ClarificationRequest)
    confidence: str = "medium"


class ActionProposal(BaseModel):
    action_type: str
    description: str
    target_object: Optional[str] = None
    requires_execution: bool = False
    simulated_only: bool = True


class ActionPlannerResult(BaseModel):
    """Specialist output for action proposals only.

    This result must not execute actions.
    """

    status: SpecialistStatus
    summary: str
    proposed_actions: list[ActionProposal] = Field(default_factory=list)
    clarification_request: ClarificationRequest = Field(default_factory=ClarificationRequest)
    confidence: str = "medium"


class RiskFlag(BaseModel):
    name: str
    severity: str
    reason: str


class RiskAssessmentResult(BaseModel):
    """Specialist output for governance/risk screening."""

    status: SpecialistStatus
    summary: str
    risk_flags: list[RiskFlag] = Field(default_factory=list)
    human_approval_required: bool = False
    audit_log_required: bool = True
    clarification_request: ClarificationRequest = Field(default_factory=ClarificationRequest)
    confidence: str = "medium"


class SupervisorNextStep(str, Enum):
    ANSWER_NOW = "answer_now"
    ASK_CLARIFICATION = "ask_clarification"
    REQUEST_WEB_EVIDENCE = "request_web_evidence"
    STORE_TOOL_PROPOSAL = "store_tool_proposal"
    REQUEST_HUMAN_APPROVAL = "request_human_approval"
    STOP_LOW_CONFIDENCE = "stop_low_confidence"


class SupervisorIntegratedAnswer(BaseModel):
    """Supervisor-level structured integration of specialist outputs."""

    summary: str
    process_result: Optional[ProcessAnalystResult] = None
    policy_result: Optional[PolicyRagResult] = None
    action_result: Optional[ActionPlannerResult] = None
    risk_result: Optional[RiskAssessmentResult] = None

    next_step: SupervisorNextStep
    final_answer_ready: bool
    missing_items: list[str] = Field(default_factory=list)
    confidence: str = "medium"