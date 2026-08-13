from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from orchestration.final_answer_context import FinalAnswerEvidenceContext
from orchestration.followup_routes import FollowUpRouteResult
from orchestration.runtime_event_log import RuntimeEventLogger, RuntimeTraceEvent
from pi_schemas.multi_agent import ActionExecutionResult, ApprovalRequest, MultiAgentDiagnosisAnswer
from tool_registry.custom_function_schemas import (
    CustomAnalysisExecutionResult,
    StoredCustomFunctionArtifact,
)


RuntimeStatus = Literal[
    "answered_without_followup",
    "answered_after_followup",
    "approval_pending",
    "approval_rejected",
    "answered_after_approval",
    "followup_pending",
    "needs_clarification",
    "partial",
    "blocked",
    "failed",
]


class ProcessIntelligenceRuntimeResult(BaseModel):
    user_input: str
    initial_flow_result: dict[str, Any]
    initial_answer: MultiAgentDiagnosisAnswer
    followup_result: FollowUpRouteResult | None = None
    final_answer_context: FinalAnswerEvidenceContext | None = None
    final_answer: MultiAgentDiagnosisAnswer
    runtime_status: RuntimeStatus
    notes: list[str] = Field(default_factory=list)
    runtime_events: list[RuntimeTraceEvent] = Field(default_factory=list)
    trace_id: str
    exported_files: dict[str, str] = Field(default_factory=dict)
    custom_function_artifact: StoredCustomFunctionArtifact | None = None
    custom_execution_result: CustomAnalysisExecutionResult | None = None
    approval_required: bool = False
    approval_request: ApprovalRequest | None = None
    approval_decision: Literal["approve", "reject", "skip"] | None = None
    action_execution_result: ActionExecutionResult | None = None
    simulation_executed: bool = False
    business_action_executed: bool = False


def assemble_runtime_result(
    *,
    logger: RuntimeEventLogger,
    export_trace_dir: Path | None,
    **kwargs: Any,
) -> ProcessIntelligenceRuntimeResult:
    exported_files = logger.write_all(export_trace_dir) if export_trace_dir else {}
    return ProcessIntelligenceRuntimeResult(
        **kwargs,
        trace_id=logger.trace_id,
        runtime_events=logger.events,
        exported_files=exported_files,
    )
