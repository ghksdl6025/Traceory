from pathlib import Path
from typing import Any, Callable, Literal

from agents import Runner
from pydantic import BaseModel, Field

from orchestration.final_answer_composer import compose_final_answer_from_context
from orchestration.final_answer_context import (
    FinalAnswerEvidenceContext,
    build_final_answer_evidence_context,
)
from orchestration.followup_routes import FollowUpRouteResult, handle_multi_agent_follow_up_route
from orchestration.process_improvement_flow import run_full_process_improvement_flow
from orchestration.runtime_event_log import RuntimeEventLogger, RuntimeTraceEvent
from orchestration.action_approval import (
    APPROVAL_LOG_PATH,
    EXECUTION_LOG_PATH,
    answer_requires_human_approval,
    create_approval_request,
    record_approval_decision,
    simulated_action_executions,
)
from pi_agents.multi_agent_agents import agent_for_model, custom_function_implementation_agent
from pi_schemas.multi_agent import (
    ActionExecutionResult,
    ApprovalRequest,
    MultiAgentDiagnosisAnswer,
    PolicyRetrievalResult,
    SupervisorNextStep,
    WebEvidenceRequest,
)
from tool_registry.custom_analysis_registry import CustomAnalysisRegistry
from tool_registry.custom_function_sandbox import (
    load_generated_function,
    run_generated_function_sandbox,
)
from tool_registry.custom_function_schemas import (
    CustomAnalysisExecutionResult,
    CustomFunctionGenerationRequest,
    CustomFunctionLifecycleStatus,
    GeneratedCustomFunction,
    RegisteredCustomAnalysisTool,
    StoredCustomFunctionArtifact,
)
from tool_registry.custom_function_store import CustomFunctionArtifactStore
from tool_registry.custom_function_validator import validate_generated_custom_function
from tool_registry.proposal_store import ToolProposalStore
from tools.event_log_tools import load_log
from web_evidence.provider import WebEvidenceProvider


RuntimeStatus = Literal[
    "answered_without_followup",
    "answered_after_followup",
    "approval_pending",
    "approval_rejected",
    "answered_after_approval",
    "followup_pending",
    "blocked",
    "failed",
]

RuntimeDecision = Literal["approve", "reject", "skip"]


class ApprovalDecisionPrompt(BaseModel):
    user_input: str
    summary: str
    proposed_action: dict[str, Any] | None = None
    risk_assessment: dict[str, Any] | None = None
    approval_id: str | None = None


class CustomFunctionGenerationDecisionPrompt(BaseModel):
    proposal_id: str | None = None
    proposed_tool_name: str | None = None
    purpose: str | None = None
    safety_limits: list[str] = Field(default_factory=list)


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


async def run_process_intelligence_runtime(
    *,
    user_input: str,
    proposal_store_path: Path,
    web_evidence_provider: WebEvidenceProvider | None = None,
    runtime_logger: RuntimeEventLogger | None = None,
    export_trace_dir: Path | None = None,
    force_web_followup: bool = False,
    allow_custom_function_generation: bool = False,
    custom_function_generation_decision: RuntimeDecision | None = None,
    approval_decision: RuntimeDecision | None = None,
    approval_decision_provider: Callable[[ApprovalDecisionPrompt], RuntimeDecision] | None = None,
    custom_function_generation_decision_provider: Callable[
        [CustomFunctionGenerationDecisionPrompt], RuntimeDecision
    ] | None = None,
    interactive_approval: bool = False,
    auto_register_readonly_custom_function: bool = True,
    execute_registered_custom_function_once: bool = True,
    custom_function_artifact_root: Path = Path("logs/custom_functions"),
    approval_log_path: Path = APPROVAL_LOG_PATH,
    action_execution_log_path: Path = EXECUTION_LOG_PATH,
    event_log_path: str | Path | None = None,
    documentation_path: str | Path | None = None,
    analysis_context: dict[str, Any] | None = None,
    model: str | None = None,
) -> ProcessIntelligenceRuntimeResult:
    _ = interactive_approval
    notes: list[str] = []
    logger = runtime_logger or RuntimeEventLogger()
    runtime_started = logger.started("Runtime started", user_input=user_input)
    logger.completed("User question received", parent_event_id=runtime_started.event_id, user_input=user_input)

    try:
        flow_started = logger.started("Full MCP-backed flow started", parent_event_id=runtime_started.event_id)
        flow_kwargs: dict[str, Any] = {
            "question": user_input,
            "interactive_approval": False,
            "model": model,
        }
        if event_log_path is not None:
            flow_kwargs["event_log_path"] = str(event_log_path)
        if documentation_path is not None:
            flow_kwargs["documentation_path"] = str(documentation_path)
        if analysis_context:
            flow_kwargs["analysis_context"] = analysis_context
        initial_flow_result = await run_full_process_improvement_flow(**flow_kwargs)
        logger.completed(
            "Full MCP-backed flow completed",
            parent_event_id=flow_started.event_id,
            output_summary=f"status={initial_flow_result.get('status')}",
            metadata=_flow_metadata(initial_flow_result),
        )
        _log_mcp_evidence(logger, initial_flow_result, flow_started.event_id)
        initial_answer = _enforce_followup_contract(
            _suppress_unrequested_action(
                _extract_initial_answer(initial_flow_result),
                user_input=user_input,
            )
        )
        logger.completed(
            "Initial answer extracted",
            parent_event_id=flow_started.event_id,
            agent_name="supervisor_agent",
            output_summary=f"status={initial_answer.status}; next_step={_next_step(initial_answer).value}",
        )
    except Exception as exc:
        answer = _failure_answer(user_input, f"Runtime failed before follow-up: {exc}")
        logger.failed("Runtime failed", str(exc), parent_event_id=runtime_started.event_id)
        return _result(
            logger=logger,
            export_trace_dir=export_trace_dir,
            user_input=user_input,
            initial_flow_result={},
            initial_answer=answer,
            final_answer=answer,
            runtime_status="failed",
            notes=[f"{type(exc).__name__}: {exc}"],
        )

    if force_web_followup:
        initial_answer = _force_web_followup(initial_answer)
        notes.append("Web follow-up forced for demo.")
        logger.completed(
            "Web follow-up forced for demo",
            parent_event_id=runtime_started.event_id,
            route="request_web_evidence",
        )

    next_step = _next_step(initial_answer)

    if next_step == SupervisorNextStep.REQUEST_HUMAN_APPROVAL:
        return _handle_approval_route(
            logger=logger,
            export_trace_dir=export_trace_dir,
            runtime_started_event_id=runtime_started.event_id,
            user_input=user_input,
            initial_flow_result=initial_flow_result,
            initial_answer=initial_answer,
            approval_decision=approval_decision or "skip",
            approval_decision_provider=approval_decision_provider,
            approval_log_path=approval_log_path,
            action_execution_log_path=action_execution_log_path,
            notes=notes,
        )

    if next_step == SupervisorNextStep.ANSWER_NOW:
        logger.skipped(
            "Follow-up route skipped",
            parent_event_id=runtime_started.event_id,
            route="none",
            output_summary="Initial answer is final.",
        )
        logger.completed("Runtime completed", parent_event_id=runtime_started.event_id)
        return _result(
            logger=logger,
            export_trace_dir=export_trace_dir,
            user_input=user_input,
            initial_flow_result=initial_flow_result,
            initial_answer=initial_answer,
            final_answer=initial_answer,
            runtime_status="answered_without_followup",
            notes=notes,
        )

    if next_step not in {
        SupervisorNextStep.STORE_TOOL_PROPOSAL,
        SupervisorNextStep.REQUEST_WEB_EVIDENCE,
    }:
        notes.append(f"Unsupported follow-up next_step: {next_step}")
        logger.skipped("Follow-up route skipped", parent_event_id=runtime_started.event_id, route=next_step.value)
        logger.completed("Runtime completed", parent_event_id=runtime_started.event_id)
        return _result(
            logger=logger,
            export_trace_dir=export_trace_dir,
            user_input=user_input,
            initial_flow_result=initial_flow_result,
            initial_answer=initial_answer,
            final_answer=initial_answer,
            runtime_status="blocked",
            notes=notes,
        )

    followup_started = logger.started(
        "Follow-up route started",
        parent_event_id=runtime_started.event_id,
        route=next_step.value,
    )
    if next_step == SupervisorNextStep.REQUEST_WEB_EVIDENCE:
        logger.completed(
            "Web evidence requested",
            parent_event_id=followup_started.event_id,
            route=next_step.value,
            evidence_type="external_web",
        )
    if next_step == SupervisorNextStep.STORE_TOOL_PROPOSAL:
        logger.completed(
            "Tool proposal requested",
            parent_event_id=followup_started.event_id,
            route=next_step.value,
            proposal_id=None,
        )
    followup_result = handle_multi_agent_follow_up_route(
        answer=initial_answer,
        proposal_store_path=proposal_store_path,
        web_evidence_provider=web_evidence_provider,
    )
    _log_followup_result(logger, followup_result, followup_started.event_id)

    if followup_result.status == "pending":
        logger.pending("Runtime completed", parent_event_id=runtime_started.event_id)
        return _result(
            logger=logger,
            export_trace_dir=export_trace_dir,
            user_input=user_input,
            initial_flow_result=initial_flow_result,
            initial_answer=initial_answer,
            followup_result=followup_result,
            final_answer=initial_answer,
            runtime_status="followup_pending",
            notes=notes,
        )

    if followup_result.status == "failed":
        logger.failed("Runtime failed", followup_result.message, parent_event_id=runtime_started.event_id)
        return _result(
            logger=logger,
            export_trace_dir=export_trace_dir,
            user_input=user_input,
            initial_flow_result=initial_flow_result,
            initial_answer=initial_answer,
            followup_result=followup_result,
            final_answer=initial_answer,
            runtime_status="failed",
            notes=notes,
        )

    final_answer_context = build_final_answer_evidence_context(
        initial_answer=initial_answer,
        followup_result=followup_result,
    )
    logger.completed(
        "Final answer context built",
        parent_event_id=followup_started.event_id,
        evidence_type="external_web" if final_answer_context.external_web_evidence else None,
        metadata={"external_web_items": _web_item_count(followup_result)},
    )

    if next_step == SupervisorNextStep.REQUEST_WEB_EVIDENCE:
        compose_started = logger.started("Final answer composer started", parent_event_id=followup_started.event_id, agent_name="final_answer_agent")
        try:
            final_answer = await _compose_final_answer(final_answer_context, model)
            logger.completed(
                "Final answer composer completed",
                parent_event_id=compose_started.event_id,
                agent_name="final_answer_agent",
                output_summary=f"status={final_answer.status}",
            )
        except Exception as exc:
            logger.failed("Final answer composer failed", str(exc), parent_event_id=compose_started.event_id, agent_name="final_answer_agent")
            logger.failed("Runtime failed", str(exc), parent_event_id=runtime_started.event_id)
            return _result(
                logger=logger,
                export_trace_dir=export_trace_dir,
                user_input=user_input,
                initial_flow_result=initial_flow_result,
                initial_answer=initial_answer,
                followup_result=followup_result,
                final_answer_context=final_answer_context,
                final_answer=initial_answer,
                runtime_status="failed",
                notes=[*notes, f"{type(exc).__name__}: {exc}"],
            )
    else:
        final_answer = initial_answer
        notes.append("Tool proposal was stored for review only; no tool was registered or executed.")
        custom_artifact = None
        custom_execution_result = None
        if allow_custom_function_generation:
            custom_function_generation_decision = _custom_generation_decision(
                followup_result=followup_result,
                decision=custom_function_generation_decision,
                provider=custom_function_generation_decision_provider,
            )
            custom_artifact, custom_execution_result = await _handle_custom_function_lifecycle(
                logger=logger,
                parent_event_id=followup_started.event_id,
                followup_result=followup_result,
                proposal_store_path=proposal_store_path,
                artifact_root=custom_function_artifact_root,
                decision=custom_function_generation_decision,
                auto_register=auto_register_readonly_custom_function,
                execute_once=execute_registered_custom_function_once,
                event_log_path=event_log_path,
                model=model,
            )
            if custom_execution_result and custom_execution_result.executed_once:
                followup_result.metadata["custom_execution_result"] = custom_execution_result.model_dump(mode="json")
                final_answer_context = build_final_answer_evidence_context(
                    initial_answer=initial_answer,
                    followup_result=followup_result,
                )
                compose_started = logger.started(
                    "Final answer composer started",
                    parent_event_id=followup_started.event_id,
                    agent_name="final_answer_agent",
                )
                final_answer = await _compose_final_answer(final_answer_context, model)
                logger.completed(
                    "Final answer composer completed",
                    parent_event_id=compose_started.event_id,
                    agent_name="final_answer_agent",
                    output_summary=f"status={final_answer.status}",
                )
                notes.append("Custom read-only function executed once as event_log evidence.")
            elif custom_function_generation_decision == "reject":
                notes.append("Custom function generation was rejected; proposal remained stored only.")
            else:
                notes.append("Custom function generation was skipped or failed; proposal remained stored only.")

    logger.completed("Runtime completed", parent_event_id=runtime_started.event_id)
    return _result(
        logger=logger,
        export_trace_dir=export_trace_dir,
        user_input=user_input,
        initial_flow_result=initial_flow_result,
        initial_answer=initial_answer,
        followup_result=followup_result,
        final_answer_context=final_answer_context,
        final_answer=final_answer,
        runtime_status="answered_after_followup",
        notes=notes,
        custom_function_artifact=custom_artifact if next_step == SupervisorNextStep.STORE_TOOL_PROPOSAL else None,
        custom_execution_result=custom_execution_result if next_step == SupervisorNextStep.STORE_TOOL_PROPOSAL else None,
    )


def _handle_approval_route(
    *,
    logger: RuntimeEventLogger,
    export_trace_dir: Path | None,
    runtime_started_event_id: str,
    user_input: str,
    initial_flow_result: dict[str, Any],
    initial_answer: MultiAgentDiagnosisAnswer,
    approval_decision: RuntimeDecision,
    approval_decision_provider: Callable[[ApprovalDecisionPrompt], RuntimeDecision] | None,
    approval_log_path: Path,
    action_execution_log_path: Path,
    notes: list[str],
) -> ProcessIntelligenceRuntimeResult:
    logger.completed(
        "Action proposal detected",
        parent_event_id=runtime_started_event_id,
        actor="runtime",
        output_summary=_action_summary(initial_answer),
    )
    logger.completed(
        "Risk assessment completed",
        parent_event_id=runtime_started_event_id,
        actor="runtime",
        output_summary=_risk_summary(initial_answer),
    )

    approval_request = _approval_request_from_flow(initial_flow_result)
    if approval_request is None:
        approval_request = create_approval_request(
            answer=initial_answer,
            user_input=user_input,
            path=approval_log_path,
        )

    logger.completed(
        "Approval requested",
        parent_event_id=runtime_started_event_id,
        approval_id=approval_request.approval_id,
        route=SupervisorNextStep.REQUEST_HUMAN_APPROVAL.value,
        output_summary=f"status={approval_request.status}",
    )

    if approval_decision == "skip" and approval_decision_provider is not None:
        approval_decision = approval_decision_provider(
            ApprovalDecisionPrompt(
                user_input=user_input,
                summary=initial_answer.summary,
                proposed_action=_model_dump(initial_answer.proposed_action),
                risk_assessment=_model_dump(initial_answer.risk_assessment),
                approval_id=approval_request.approval_id,
            )
        )

    if approval_decision == "skip":
        final_answer = _answer_with_action_note(
            initial_answer,
            "Human approval is pending. No simulation ran and no real business action was executed.",
            status="approval_pending",
            next_step=SupervisorNextStep.REQUEST_HUMAN_APPROVAL,
            final_answer_ready=False,
        )
        notes.append("Approval decision skipped; approval remains pending.")
        logger.pending(
            "Approval pending",
            parent_event_id=runtime_started_event_id,
            approval_id=approval_request.approval_id,
            route=SupervisorNextStep.REQUEST_HUMAN_APPROVAL.value,
        )
        logger.pending("Runtime completed", parent_event_id=runtime_started_event_id)
        return _result(
            logger=logger,
            export_trace_dir=export_trace_dir,
            user_input=user_input,
            initial_flow_result=initial_flow_result,
            initial_answer=initial_answer,
            final_answer_context=_approval_context(
                initial_answer=initial_answer,
                approval_request=approval_request,
                action_execution_result=None,
                ready_for_final_answer=False,
            ),
            final_answer=final_answer,
            runtime_status="approval_pending",
            notes=notes,
            approval_required=True,
            approval_request=approval_request,
            approval_decision="skip",
        )

    approved = approval_decision == "approve"
    decided = record_approval_decision(
        approval=approval_request,
        approved=approved,
        reason=_approval_reason(approval_decision),
        path=approval_log_path,
    )
    logger.completed(
        "Approval decision recorded",
        parent_event_id=runtime_started_event_id,
        approval_id=decided.approval_id,
        route=SupervisorNextStep.REQUEST_HUMAN_APPROVAL.value,
        output_summary=f"decision={decided.status}",
    )

    if not approved:
        final_answer = _answer_with_action_note(
            initial_answer,
            "Human approval was rejected. No simulation ran and no real business action was executed.",
            status="approval_rejected",
            next_step=SupervisorNextStep.ANSWER_NOW,
            final_answer_ready=True,
        )
        notes.append("Approval was rejected; no simulation execution was run.")
        logger.skipped(
            "Approval rejected",
            parent_event_id=runtime_started_event_id,
            approval_id=decided.approval_id,
            route=SupervisorNextStep.REQUEST_HUMAN_APPROVAL.value,
        )
        logger.completed("Runtime completed", parent_event_id=runtime_started_event_id)
        return _result(
            logger=logger,
            export_trace_dir=export_trace_dir,
            user_input=user_input,
            initial_flow_result=initial_flow_result,
            initial_answer=initial_answer,
            final_answer_context=_approval_context(
                initial_answer=initial_answer,
                approval_request=decided,
                action_execution_result=None,
                ready_for_final_answer=True,
            ),
            final_answer=final_answer,
            runtime_status="approval_rejected",
            notes=notes,
            approval_required=True,
            approval_request=decided,
            approval_decision="reject",
        )

    execution_started = logger.started(
        "Simulation action execution started",
        parent_event_id=runtime_started_event_id,
        approval_id=decided.approval_id,
        tool_name="simulate_action_execution",
    )
    try:
        execution_result = simulated_action_executions(
            approval=decided,
            path=action_execution_log_path,
        )
    except Exception as exc:
        logger.failed(
            "Simulation action execution failed",
            str(exc),
            parent_event_id=execution_started.event_id,
            approval_id=decided.approval_id,
        )
        logger.failed("Runtime failed", str(exc), parent_event_id=runtime_started_event_id)
        return _result(
            logger=logger,
            export_trace_dir=export_trace_dir,
            user_input=user_input,
            initial_flow_result=initial_flow_result,
            initial_answer=initial_answer,
            final_answer_context=_approval_context(
                initial_answer=initial_answer,
                approval_request=decided,
                action_execution_result=execution_result,
                ready_for_final_answer=True,
            ),
            final_answer=initial_answer,
            runtime_status="failed",
            notes=[*notes, f"{type(exc).__name__}: {exc}"],
            approval_required=True,
            approval_request=decided,
            approval_decision="approve",
            business_action_executed=False,
        )

    logger.completed(
        "Simulation action execution completed",
        parent_event_id=execution_started.event_id,
        approval_id=decided.approval_id,
        tool_name="simulate_action_execution",
        output_summary=f"status={execution_result.status}",
        metadata={
            "simulation_only": execution_result.simulation_only,
            "business_action_executed": execution_result.business_action_executed,
            "real_execution_performed": execution_result.real_execution_performed,
        },
    )
    final_answer = _answer_with_action_note(
        initial_answer,
        (
            "Human approval was granted and the action was simulated only. "
            "No real business action was executed."
        ),
        status="answered_after_approval",
        next_step=SupervisorNextStep.ANSWER_NOW,
        final_answer_ready=True,
    )
    notes.append("Approved action was simulated only; no real business action was executed.")
    logger.completed("Runtime completed", parent_event_id=runtime_started_event_id)
    return _result(
        logger=logger,
        export_trace_dir=export_trace_dir,
        user_input=user_input,
        initial_flow_result=initial_flow_result,
        initial_answer=initial_answer,
        final_answer_context=_approval_context(
            initial_answer=initial_answer,
            approval_request=decided,
            action_execution_result=execution_result,
            ready_for_final_answer=True,
        ),
        final_answer=final_answer,
        runtime_status="answered_after_approval",
        notes=notes,
        approval_required=True,
        approval_request=decided,
        approval_decision="approve",
        action_execution_result=execution_result,
        simulation_executed=execution_result.status == "simulated_completed",
        business_action_executed=execution_result.business_action_executed,
    )


async def _handle_custom_function_lifecycle(
    *,
    logger: RuntimeEventLogger,
    parent_event_id: str,
    followup_result: FollowUpRouteResult,
    proposal_store_path: Path,
    artifact_root: Path,
    decision: RuntimeDecision,
    auto_register: bool,
    execute_once: bool,
    event_log_path: str | Path | None,
    model: str | None,
) -> tuple[StoredCustomFunctionArtifact | None, CustomAnalysisExecutionResult | None]:
    proposal_id = followup_result.metadata.get("proposal_id")
    if not proposal_id:
        logger.failed("Custom function generation failed", "Missing proposal_id", parent_event_id=parent_event_id)
        return None, None

    logger.completed(
        "Custom function generation approval requested",
        parent_event_id=parent_event_id,
        proposal_id=proposal_id,
    )
    if decision != "approve":
        activity = "Custom function generation rejected" if decision == "reject" else "Custom function registration skipped"
        logger.skipped(activity, parent_event_id=parent_event_id, proposal_id=proposal_id)
        return None, None

    logger.completed(
        "Custom function generation approved",
        parent_event_id=parent_event_id,
        proposal_id=proposal_id,
    )
    stored = ToolProposalStore(proposal_store_path).get_proposal(proposal_id)
    request = CustomFunctionGenerationRequest(
        proposal_id=proposal_id,
        proposed_tool_name=stored.proposal.name,
        purpose=stored.proposal.description,
        user_visible_generation_plan=(
            "Generate one read-only Python event-log analysis function, validate it, "
            "sandbox-test it, and optionally register it in the custom read-only registry."
        ),
        input_schema=stored.proposal.input_schema,
        output_schema=stored.proposal.output_schema,
    )

    implementation_started = logger.started(
        "Custom function implementation started",
        parent_event_id=parent_event_id,
        agent_name="custom_function_implementation_agent",
        proposal_id=proposal_id,
    )
    try:
        if model:
            generated = await generate_custom_function_implementation(request, model=model)
        else:
            generated = await generate_custom_function_implementation(request)
        logger.completed(
            "Custom function implementation generated",
            parent_event_id=implementation_started.event_id,
            agent_name="custom_function_implementation_agent",
            proposal_id=proposal_id,
            tool_name=generated.entry_function_name,
        )

        validation_started = logger.started(
            "Custom function static validation started",
            parent_event_id=parent_event_id,
            proposal_id=proposal_id,
        )
        validation_report = validate_generated_custom_function(generated)
        logger.completed(
            "Custom function static validation completed",
            parent_event_id=validation_started.event_id,
            proposal_id=proposal_id,
            output_summary=f"valid={validation_report.is_valid}",
        )
        artifact_store = CustomFunctionArtifactStore(artifact_root)
        if not validation_report.is_valid:
            artifact = artifact_store.store(
                proposal_id=proposal_id,
                metadata=request.model_dump(mode="json"),
                generated=generated,
                validation_report=validation_report,
            )
            logger.failed("Custom function generation failed", "; ".join(validation_report.issues), parent_event_id=parent_event_id, proposal_id=proposal_id)
            logger.completed("Custom function artifact stored", parent_event_id=parent_event_id, proposal_id=proposal_id)
            return artifact, None

        sandbox_started = logger.started(
            "Custom function sandbox test started",
            parent_event_id=parent_event_id,
            proposal_id=proposal_id,
        )
        sandbox_result = run_generated_function_sandbox(generated)
        logger.completed(
            "Custom function sandbox test completed",
            parent_event_id=sandbox_started.event_id,
            proposal_id=proposal_id,
            output_summary=f"passed={sandbox_result.passed}",
            metadata={
                "timeout": sandbox_result.timed_out,
                "duration_ms": sandbox_result.duration_ms,
                "output_size_chars": sandbox_result.output_size_chars,
                "error_summary": sandbox_result.error,
            },
        )
        if not sandbox_result.passed:
            artifact = artifact_store.store(
                proposal_id=proposal_id,
                metadata=request.model_dump(mode="json"),
                generated=generated,
                validation_report=validation_report,
                sandbox_result=sandbox_result,
            )
            logger.failed("Custom function generation failed", sandbox_result.error or "sandbox failed", parent_event_id=parent_event_id, proposal_id=proposal_id)
            logger.completed("Custom function artifact stored", parent_event_id=parent_event_id, proposal_id=proposal_id)
            return artifact, None

        registration = None
        execution_result = None
        if auto_register:
            handler = load_generated_function(generated)
            registration = RegisteredCustomAnalysisTool(
                proposal_id=proposal_id,
                name=generated.proposed_tool_name,
                description=generated.purpose,
                entry_function_name=generated.entry_function_name,
                input_schema=generated.input_schema,
                output_schema=generated.output_schema,
            )
            registry = CustomAnalysisRegistry()
            try:
                registry.register(
                    registration,
                    handler,
                    validation_report=validation_report,
                    sandbox_result=sandbox_result,
                )
            except Exception as exc:
                artifact = artifact_store.store(
                    proposal_id=proposal_id,
                    metadata=request.model_dump(mode="json"),
                    generated=generated,
                    validation_report=validation_report,
                    sandbox_result=sandbox_result,
                )
                logger.failed("Custom read-only function registration failed", str(exc), parent_event_id=parent_event_id, proposal_id=proposal_id)
                logger.completed("Custom function artifact stored", parent_event_id=parent_event_id, proposal_id=proposal_id)
                return artifact, None
            logger.completed(
                "Custom read-only function registered",
                parent_event_id=parent_event_id,
                proposal_id=proposal_id,
                tool_name=registration.name,
            )
            if execute_once:
                execution_started = logger.started(
                    "Custom read-only function execution started",
                    parent_event_id=parent_event_id,
                    proposal_id=proposal_id,
                    tool_name=registration.name,
                    evidence_type="event_log",
                )
                execution_result = registry.call_tool(
                    registration.name,
                    _current_event_log_records(event_log_path),
                )
                execution_result = execution_result.model_copy(
                    update={
                        "validation_status": validation_report.status,
                        "sandbox_status": sandbox_result.status,
                        "registration_status": registration.registration_status,
                        "registered_readonly": registration.registered_readonly,
                    }
                )
                if execution_result.executed_once:
                    logger.completed(
                        "Custom read-only function execution completed",
                        parent_event_id=execution_started.event_id,
                        proposal_id=proposal_id,
                        tool_name=registration.name,
                        evidence_type="event_log",
                        output_summary="executed_as_event_log_evidence",
                        metadata={
                            "timeout": execution_result.timed_out,
                            "duration_ms": execution_result.duration_ms,
                            "output_size_chars": execution_result.output_size_chars,
                            "output_summary": execution_result.output_summary,
                        },
                    )
                else:
                    logger.failed(
                        "Custom read-only function execution completed",
                        execution_result.error or "execution failed",
                        parent_event_id=execution_started.event_id,
                        proposal_id=proposal_id,
                        tool_name=registration.name,
                        metadata={
                            "timeout": execution_result.timed_out,
                            "duration_ms": execution_result.duration_ms,
                            "output_size_chars": execution_result.output_size_chars,
                            "error_summary": execution_result.error,
                        },
                    )
        else:
            logger.skipped("Custom function registration skipped", parent_event_id=parent_event_id, proposal_id=proposal_id)

        artifact = artifact_store.store(
            proposal_id=proposal_id,
            metadata=request.model_dump(mode="json"),
            generated=generated,
            validation_report=validation_report,
            sandbox_result=sandbox_result,
            registration=registration,
            execution_result=execution_result,
        )
        logger.completed("Custom function artifact stored", parent_event_id=parent_event_id, proposal_id=proposal_id)
        return artifact, execution_result
    except Exception as exc:
        logger.failed("Custom function generation failed", str(exc), parent_event_id=parent_event_id, proposal_id=proposal_id)
        return None, None


async def generate_custom_function_implementation(
    request: CustomFunctionGenerationRequest,
    model: str | None = None,
) -> GeneratedCustomFunction:
    prompt = (
        "Generate a safe read-only custom process-analysis function for this "
        "approved proposal. Return GeneratedCustomFunction only.\n\n"
        f"{request.model_dump_json(indent=2)}"
    )
    result = await Runner.run(agent_for_model(custom_function_implementation_agent, model), prompt)
    output = result.final_output
    if isinstance(output, GeneratedCustomFunction):
        return output
    return GeneratedCustomFunction.model_validate(output)


async def _compose_final_answer(
    context: FinalAnswerEvidenceContext,
    model: str | None,
) -> MultiAgentDiagnosisAnswer:
    if model:
        return await compose_final_answer_from_context(context, model=model)
    return await compose_final_answer_from_context(context)


def _current_event_log_records(event_log_path: str | Path | None = None) -> list[dict[str, Any]]:
    df = load_log(event_log_path).copy()
    df["timestamp"] = df["timestamp"].astype(str)
    return df.to_dict(orient="records")


def _extract_initial_answer(flow_result: Any) -> MultiAgentDiagnosisAnswer:
    if isinstance(flow_result, dict):
        raw_answer = flow_result.get("agentic_answer") or flow_result.get("final_answer")
    else:
        raw_answer = getattr(flow_result, "agentic_answer", None) or getattr(
            flow_result, "final_answer", None
        )

    if raw_answer is None:
        raise ValueError("Initial flow result did not contain an agentic answer.")

    if isinstance(raw_answer, MultiAgentDiagnosisAnswer):
        return raw_answer

    if isinstance(raw_answer, dict) and raw_answer.get("next_step") == {}:
        raw_answer = {**raw_answer, "next_step": SupervisorNextStep.ANSWER_NOW}

    return MultiAgentDiagnosisAnswer.model_validate(raw_answer)


def _next_step(answer: MultiAgentDiagnosisAnswer) -> SupervisorNextStep:
    if isinstance(answer.next_step, SupervisorNextStep):
        return answer.next_step
    return SupervisorNextStep(answer.next_step)


def _enforce_followup_contract(answer: MultiAgentDiagnosisAnswer) -> MultiAgentDiagnosisAnswer:
    policy = answer.specialist_outputs.policy_retrieval
    process = answer.specialist_outputs.process_analysis
    needs_web = (
        answer.status == "needs_web_evidence"
        or (
            policy is not None
            and policy.web_evidence_request.needs_web_evidence
        )
        or (
            not answer.final_answer_ready
            and any(_missing_item_requests_external_evidence(item) for item in answer.missing_items)
        )
    )
    needs_tool_proposal = (
        process is not None
        and (
            process.status == "needs_new_tool"
            or (
                process.tool_gap.is_tool_gap
                and process.tool_gap.proposed_tool_draft is not None
            )
        )
    )
    if needs_web and _next_step(answer) != SupervisorNextStep.REQUEST_WEB_EVIDENCE:
        missing_items = list(answer.missing_items)
        if not missing_items:
            missing_items.append("external web evidence")
        return answer.model_copy(
            update={
                "status": "needs_web_evidence",
                "next_step": SupervisorNextStep.REQUEST_WEB_EVIDENCE,
                "final_answer_ready": False,
                "missing_items": missing_items,
            }
        )
    if needs_tool_proposal and _next_step(answer) != SupervisorNextStep.STORE_TOOL_PROPOSAL:
        missing_items = list(answer.missing_items)
        if not missing_items:
            missing_items.append("missing process-analysis capability")
        return answer.model_copy(
            update={
                "status": "needs_tool_proposal",
                "next_step": SupervisorNextStep.STORE_TOOL_PROPOSAL,
                "final_answer_ready": False,
                "missing_items": missing_items,
            }
        )
    if (
        answer_requires_human_approval(answer)
        and _next_step(answer) != SupervisorNextStep.REQUEST_HUMAN_APPROVAL
    ):
        return answer.model_copy(
            update={
                "status": "approval_required",
                "next_step": SupervisorNextStep.REQUEST_HUMAN_APPROVAL,
                "final_answer_ready": False,
            }
        )
    return answer


def _suppress_unrequested_action(
    answer: MultiAgentDiagnosisAnswer,
    *,
    user_input: str,
) -> MultiAgentDiagnosisAnswer:
    if answer.proposed_action is None:
        return answer

    if _user_requested_action(user_input):
        return answer

    return answer.model_copy(
        update={
            "status": "answered",
            "proposed_action": None,
            "risk_assessment": None,
            "next_step": SupervisorNextStep.ANSWER_NOW,
            "final_answer_ready": True,
        }
    )


def _user_requested_action(user_input: str) -> bool:
    text = user_input.lower()
    return any(
        phrase in text
        for phrase in [
            "action",
            "apply",
            "approve",
            "trigger",
            "execute",
            "notify",
            "task",
            "ticket",
            "remediation",
            "before applying",
        ]
    )


def _approval_request_from_flow(flow_result: dict[str, Any]) -> ApprovalRequest | None:
    raw = flow_result.get("approval_request")
    if raw is None:
        return None
    if isinstance(raw, ApprovalRequest):
        return raw
    return ApprovalRequest.model_validate(raw)


def _custom_generation_decision(
    *,
    followup_result: FollowUpRouteResult,
    decision: RuntimeDecision | None,
    provider: Callable[[CustomFunctionGenerationDecisionPrompt], RuntimeDecision] | None,
) -> RuntimeDecision:
    if decision is not None:
        return decision
    if provider is None:
        return "skip"
    return provider(
        CustomFunctionGenerationDecisionPrompt(
            proposal_id=followup_result.metadata.get("proposal_id"),
            proposed_tool_name=followup_result.metadata.get("proposed_tool_name"),
            purpose=followup_result.message,
            safety_limits=[
                "read-only",
                "event-log analysis only",
                "no network",
                "no file write",
                "no subprocess",
                "no business action",
                "AST validation",
                "process-isolated sandbox",
                "custom read-only registry only",
            ],
        )
    )


def _model_dump(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return value
    return None


def _approval_context(
    *,
    initial_answer: MultiAgentDiagnosisAnswer,
    approval_request: ApprovalRequest,
    action_execution_result: ActionExecutionResult | None,
    ready_for_final_answer: bool,
) -> FinalAnswerEvidenceContext:
    evidence_types = ["approval"]
    if action_execution_result is not None:
        evidence_types.append("simulated_action")
    return FinalAnswerEvidenceContext(
        initial_answer=initial_answer,
        approval_request=approval_request,
        action_execution_result=action_execution_result,
        evidence_types_available=evidence_types,
        ready_for_final_answer=ready_for_final_answer,
        missing_items=[] if ready_for_final_answer else ["human approval decision"],
    )


def _approval_reason(decision: Literal["approve", "reject", "skip"]) -> str:
    if decision == "approve":
        return "User approved simulation-only action execution."
    if decision == "reject":
        return "User rejected the proposed action."
    return "User skipped approval; request remains pending."


def _answer_with_action_note(
    answer: MultiAgentDiagnosisAnswer,
    note: str,
    *,
    status: str,
    next_step: SupervisorNextStep,
    final_answer_ready: bool,
) -> MultiAgentDiagnosisAnswer:
    summary = answer.summary.rstrip()
    if note not in summary:
        summary = f"{summary}\n\nAction approval: {note}"
    return answer.model_copy(
        update={
            "status": status,
            "summary": summary,
            "next_step": next_step,
            "final_answer_ready": final_answer_ready,
        }
    )


def _action_summary(answer: MultiAgentDiagnosisAnswer) -> str:
    action = answer.proposed_action
    if action is None:
        return "no_action"
    return f"{action.action_type}; mode={action.execution_mode}"


def _risk_summary(answer: MultiAgentDiagnosisAnswer) -> str:
    risk = answer.risk_assessment
    if risk is None:
        return "risk=unknown"
    return f"risk={risk.risk_level}; approval={risk.human_approval_required}"


def _failure_answer(user_input: str, reason: str) -> MultiAgentDiagnosisAnswer:
    return MultiAgentDiagnosisAnswer(
        status="needs_clarification",
        summary=reason,
        recommended_next_check=user_input,
        confidence="low",
        execution_trace_id="runtime_failed",
        next_step=SupervisorNextStep.ANSWER_NOW,
        final_answer_ready=True,
    )


def _missing_item_requests_external_evidence(item: str) -> bool:
    item_lower = item.lower()
    return "external" in item_lower or "web evidence" in item_lower


def _result(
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


def _flow_metadata(flow_result: dict[str, Any]) -> dict[str, Any]:
    evidence = flow_result.get("deterministic_state", {}).get("collected_evidence", {})
    return {
        "mcp_tools_called": _mcp_tools_called(evidence),
        "evidence_types": _evidence_types(evidence),
        "approval_required": flow_result.get("approval_required"),
    }


def _log_mcp_evidence(logger: RuntimeEventLogger, flow_result: dict[str, Any], parent_event_id: str) -> None:
    evidence = flow_result.get("deterministic_state", {}).get("collected_evidence", {})
    for tool_name in _mcp_tools_called(evidence):
        logger.completed(
            "MCP tool called",
            parent_event_id=parent_event_id,
            actor="mcp_client",
            tool_name=tool_name,
        )
    for evidence_type in _evidence_types(evidence):
        activity = "RAG policy retrieved" if evidence_type == "process_documentation" else "MCP evidence collection completed"
        logger.completed(
            activity,
            parent_event_id=parent_event_id,
            actor="evidence_collector",
            evidence_type=evidence_type,
        )


def _log_followup_result(logger: RuntimeEventLogger, followup_result: FollowUpRouteResult, parent_event_id: str) -> None:
    status = followup_result.status
    event_kwargs = {
        "parent_event_id": parent_event_id,
        "route": followup_result.route,
        "proposal_id": followup_result.metadata.get("proposal_id"),
        "approval_id": followup_result.metadata.get("approval_id"),
        "output_summary": f"status={status}",
        "metadata": {"external_web_items": _web_item_count(followup_result)},
    }
    if status == "pending":
        logger.pending("Follow-up route completed", **event_kwargs)
    elif status == "failed":
        logger.failed("Follow-up route completed", followup_result.message, **event_kwargs)
    else:
        logger.completed("Follow-up route completed", **event_kwargs)
    if followup_result.route == "request_web_evidence":
        logger.completed(
            "Web evidence retrieved" if status == "completed" else "Web evidence requested",
            parent_event_id=parent_event_id,
            route=followup_result.route,
            evidence_type="external_web",
            metadata={"external_web_items": _web_item_count(followup_result)},
        )
    if followup_result.route == "store_tool_proposal" and status == "stored":
        logger.completed(
            "Tool proposal stored",
            parent_event_id=parent_event_id,
            route=followup_result.route,
            proposal_id=followup_result.metadata.get("proposal_id"),
        )
    if (
        followup_result.route == "store_tool_proposal"
        and status == "failed"
        and "proposed_tool_draft" in followup_result.message
    ):
        logger.failed(
            "Tool proposal missing draft",
            followup_result.message,
            parent_event_id=parent_event_id,
            route=followup_result.route,
        )


def _mcp_tools_called(evidence: dict[str, Any]) -> list[str]:
    tools: list[str] = []
    if "transition_candidates" in evidence:
        tools.append("find_transitions")
    if "activity_statistics" in evidence:
        tools.append("get_activity_statistics")
    if "average_waiting_times" in evidence:
        tools.append("get_average_waiting_times")
    if "rework_loops" in evidence:
        tools.append("detect_rework_loops")
    if "case_durations" in evidence:
        tools.append("get_case_durations")
    if "documentation_evidence" in evidence:
        tools.append("retrieve_process_policy")
    return tools


def _evidence_types(evidence: dict[str, Any]) -> list[str]:
    types: list[str] = []
    if (
        "activity_statistics" in evidence
        or "average_waiting_times" in evidence
        or "case_durations" in evidence
        or "rework_loops" in evidence
    ):
        types.append("event_log")
    if "documentation_evidence" in evidence:
        types.append("process_documentation")
    return types


def _web_item_count(followup_result: FollowUpRouteResult | None) -> int:
    if followup_result is None:
        return 0
    result = followup_result.metadata.get("web_evidence_result") or {}
    return len(result.get("items", [])) if isinstance(result, dict) else 0


def _force_web_followup(answer: MultiAgentDiagnosisAnswer) -> MultiAgentDiagnosisAnswer:
    policy = answer.specialist_outputs.policy_retrieval or PolicyRetrievalResult(
        status="needs_web_evidence",
        notes="Web follow-up forced for demo.",
    )
    policy = policy.model_copy(
        update={
            "status": "needs_web_evidence",
            "web_evidence_request": WebEvidenceRequest(
                needs_web_evidence=True,
                search_objective=answer.summary,
                why_internal_evidence_is_insufficient="Forced demo scenario requested external evidence.",
                required_source_type="reputable external web source",
            ),
        }
    )
    outputs = answer.specialist_outputs.model_copy(update={"policy_retrieval": policy})
    return answer.model_copy(
        update={
            "status": "needs_web_evidence",
            "next_step": SupervisorNextStep.REQUEST_WEB_EVIDENCE,
            "final_answer_ready": False,
            "specialist_outputs": outputs,
        }
    )
