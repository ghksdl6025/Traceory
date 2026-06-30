from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from pi_schemas.common import EvidenceItem

ConfidenceLevel = Literal["low", "medium", "high"]


class ProcessAnalysisResult(BaseModel):
    """
    Output contract for the Process Analyst Agent.

    This agent is only allowed to report event-log / process evidence.
    It must not make policy, compliance, or action decisions.
    """

    status: Literal["completed", "insufficient_evidence", "needs_clarification"]
    relevant_step: Optional[str] = None
    bottleneck_transition: Optional[str] = None
    waiting_time_summary: Optional[str] = None
    case_outliers: List[str] = Field(default_factory=list)
    evidence: List[EvidenceItem] = Field(default_factory=list)
    confidence: ConfidenceLevel = "medium"
    notes: Optional[str] = None


class PolicyRetrievalResult(BaseModel):
    """
    Output contract for the Policy / RAG Agent.

    This agent is only allowed to report documentation, SLA, SOP, or policy evidence.
    It must not calculate process metrics or propose actions.
    """

    status: Literal["completed", "no_relevant_policy_found", "needs_clarification"]
    relevant_policy: Optional[str] = None
    sla_threshold: Optional[str] = None
    delay_causes: List[str] = Field(default_factory=list)
    evidence: List[EvidenceItem] = Field(default_factory=list)
    confidence: ConfidenceLevel = "medium"
    notes: Optional[str] = None


class ActionProposal(BaseModel):
    """
    Output contract for the Action / RPA Planner Agent.

    This agent propose actions only.
    It must not execute real actions in the MVP.
    """

    action_type: Literal[
        "create_follow_up_task",
        "notify_order_manager",
        "notify_warehouse_team",
        "trigger_rpa_bot",
        "open_manual_review",
        "no_action",
    ]
    action_description: str
    target_object: Optional[str] = None
    required_inputs: List[str] = Field(default_factory=list)
    execution_mode: Literal[
        "proposal_only",
        "simulation_only",
        "requires_human_approval",
    ] = "proposal_only"
    reason: Optional[str] = None


class RiskAssessment(BaseModel):
    """
    Output contract for the Compliance / Risk Agent.

    This agent flags governance risks.
    It must not make legal claims such as 'GDPR compliant' or 'GDPR violation'.
    """

    personal_data_involved: bool = False
    customer_or_order_data_exposed: bool = False
    permission_required: bool = False
    human_approval_required: bool = False
    audit_log_required: bool = True
    risk_level: Literal["low", "medium", "high"] = "medium"
    risk_flags: List[str] = Field(default_factory=list)
    reason: str


class SpecialistOutputs(BaseModel):
    """
    Bundle of specialist results before supervisor aggregation.
    """

    process_analysis: Optional[ProcessAnalysisResult] = None
    policy_retrieval: Optional[PolicyRetrievalResult] = None
    action_proposal: Optional[ActionProposal] = None
    risk_assessment: Optional[RiskAssessment] = None


class AgentTraceEvent(BaseModel):
    """
    One event in the multi-agent execution trace.
    Later this can be transformed into an event log.
    """

    trace_id: str
    agent_name: str
    activity: str
    status: Literal["started", "completed", "failed", "skipped"]
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    input_summary: Optional[str] = None
    output_summary: Optional[str] = None
    tools_used: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class MultiAgentDiagnosisAnswer(BaseModel):
    """
    Final answer produced by the Supervisor / Orchestration Agent.
    """

    status: Literal["answered", "needs_clarification", "blocked_by_risk"]
    summary: str
    process_finding: Optional[str] = None
    policy_finding: Optional[str] = None
    proposed_action: Optional[ActionProposal] = None
    risk_assessment: Optional[RiskAssessment] = None
    recommended_next_check: Optional[str] = None
    confidence: ConfidenceLevel = "medium"
    execution_trace_id: str


class ApprovalRequest(BaseModel):
    """
    Human approval request for a proposed operational action.
    No real action should be executed before approval.
    """

    approval_id: str
    trace_id: str
    user_input: str
    action: ActionProposal
    risk_assessment: RiskAssessment
    status: Literal["pending", "approved", "rejected"] = "pending"
    created_at: str
    decided_at: Optional[str] = None
    decision_reason: Optional[str] = None


class ActionExecutionResult(BaseModel):
    """
    Result of simulated action execution.
    This MVP never performs real-world execution.
    """

    execution_id: str
    approval_id: str
    trace_id: str
    action_type: str
    target_object: Optional[str] = None
    status: Literal[
        "simulated_completed",
        "blocked_no_approval",
        "rejected",
        "failed",
    ]
    message: str
    executed_at: str
    real_execution_performed: bool = False
