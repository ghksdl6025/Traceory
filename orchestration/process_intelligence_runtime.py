from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from orchestration.final_answer_composer import compose_final_answer_from_context
from orchestration.final_answer_context import (
    FinalAnswerEvidenceContext,
    build_final_answer_evidence_context,
)
from orchestration.followup_routes import FollowUpRouteResult, handle_multi_agent_follow_up_route
from orchestration.process_improvement_flow import run_full_process_improvement_flow
from orchestration.runtime_event_log import RuntimeEventLogger, RuntimeTraceEvent
from pi_schemas.multi_agent import (
    MultiAgentDiagnosisAnswer,
    PolicyRetrievalResult,
    SupervisorNextStep,
    WebEvidenceRequest,
)
from web_evidence.provider import WebEvidenceProvider


RuntimeStatus = Literal[
    "answered_without_followup",
    "answered_after_followup",
    "followup_pending",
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


async def run_process_intelligence_runtime(
    *,
    user_input: str,
    proposal_store_path: Path,
    web_evidence_provider: WebEvidenceProvider | None = None,
    runtime_logger: RuntimeEventLogger | None = None,
    export_trace_dir: Path | None = None,
    force_web_followup: bool = False,
) -> ProcessIntelligenceRuntimeResult:
    notes: list[str] = []
    logger = runtime_logger or RuntimeEventLogger()
    runtime_started = logger.started("Runtime started", user_input=user_input)
    logger.completed("User question received", parent_event_id=runtime_started.event_id, user_input=user_input)

    try:
        flow_started = logger.started("Full MCP-backed flow started", parent_event_id=runtime_started.event_id)
        initial_flow_result = await run_full_process_improvement_flow(
            question=user_input,
            interactive_approval=False,
        )
        logger.completed(
            "Full MCP-backed flow completed",
            parent_event_id=flow_started.event_id,
            output_summary=f"status={initial_flow_result.get('status')}",
            metadata=_flow_metadata(initial_flow_result),
        )
        _log_mcp_evidence(logger, initial_flow_result, flow_started.event_id)
        initial_answer = _enforce_followup_contract(_extract_initial_answer(initial_flow_result))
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
            final_answer = await compose_final_answer_from_context(final_answer_context)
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
    )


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
    return answer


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
    if "average_waiting_times" in evidence:
        tools.append("get_average_waiting_times")
    if "case_durations" in evidence:
        tools.append("get_case_durations")
    if "documentation_evidence" in evidence:
        tools.append("retrieve_process_policy")
    return tools


def _evidence_types(evidence: dict[str, Any]) -> list[str]:
    types: list[str] = []
    if "average_waiting_times" in evidence or "case_durations" in evidence:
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
