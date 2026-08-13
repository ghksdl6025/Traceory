import asyncio
from pathlib import Path
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field

from orchestration.custom_analysis_followup import execute_custom_analysis_followup
from orchestration.final_answer_composer import (
    GroundedFinalAnswerResolution,
    build_evidence_only_resolution,
    deterministic_record_text,
    resolve_grounded_final_answer_from_context,
)
from orchestration.final_answer_context import (
    FinalAnswerEvidenceContext,
    build_final_answer_evidence_context,
    build_final_answer_prompt_payload,
)
from orchestration.followup_routes import FollowUpRouteResult, handle_multi_agent_follow_up_route
from orchestration.initial_analysis import (
    ensure_initial_analysis_result,
    run_initial_analysis,
)
from orchestration.runtime_evidence_normalizer import (
    build_custom_analysis_evidence_catalog,
    merge_runtime_evidence_catalogs,
)
from orchestration.runtime_event_log import RuntimeEventLogger
from orchestration.runtime_result_builder import (
    ProcessIntelligenceRuntimeResult,
    RuntimeStatus,
    assemble_runtime_result,
)
from orchestration.runtime_routes import RuntimeRoute, decide_runtime_route
from pi_schemas.multi_agent import (
    MultiAgentDiagnosisAnswer,
    PolicyRetrievalResult,
    SupervisorNextStep,
    WebEvidenceRequest,
)
from pi_schemas.runtime_evidence import RuntimeEvidenceCatalog
from pi_schemas.grounded_claims import grounding_failure_note, grounding_outcome_note
from tool_registry.custom_function_schemas import (
    CustomAnalysisExecutionResult,
    StoredCustomFunctionArtifact,
)
from web_evidence.provider import WebEvidenceProvider


RuntimeDecision = Literal["approve", "reject", "skip"]


class CustomFunctionGenerationDecisionPrompt(BaseModel):
    proposal_id: str | None = None
    proposed_tool_name: str | None = None
    purpose: str | None = None
    safety_limits: list[str] = Field(default_factory=list)


async def run_process_intelligence_runtime(
    *,
    user_input: str,
    raw_user_question: str | None = None,
    proposal_store_path: Path,
    web_evidence_provider: WebEvidenceProvider | None = None,
    runtime_logger: RuntimeEventLogger | None = None,
    export_trace_dir: Path | None = None,
    force_web_followup: bool = False,
    allow_custom_function_generation: bool = False,
    custom_function_generation_decision: RuntimeDecision | None = None,
    custom_function_generation_decision_provider: Callable[
        [CustomFunctionGenerationDecisionPrompt], RuntimeDecision
    ] | None = None,
    auto_register_readonly_custom_function: bool = True,
    execute_registered_custom_function_once: bool = True,
    custom_function_artifact_root: Path = Path("logs/custom_functions"),
    event_log_path: str | Path | None = None,
    documentation_path: str | Path | None = None,
    analysis_context: dict[str, Any] | None = None,
    process_story_evidence_catalog: RuntimeEvidenceCatalog | dict[str, Any] | None = None,
    response_language: Literal["English", "German"] = "English",
    model: str | None = None,
    cancellation_requested: Callable[[], bool] | None = None,
) -> ProcessIntelligenceRuntimeResult:
    agent_prompt_context = user_input
    effective_raw_user_question = (
        raw_user_question if raw_user_question is not None else user_input
    )
    notes: list[str] = []
    story_evidence_catalog = _validated_optional_evidence_catalog(
        process_story_evidence_catalog,
        warning="Selected Process Story evidence catalog could not be validated.",
    )
    logger = runtime_logger or RuntimeEventLogger()
    runtime_started = logger.started(
        "Runtime started",
        user_input=effective_raw_user_question,
    )
    logger.completed(
        "User question received",
        parent_event_id=runtime_started.event_id,
        user_input=effective_raw_user_question,
    )

    if force_web_followup:
        initial_answer = _force_web_followup(
            MultiAgentDiagnosisAnswer(
                status="needs_web_evidence",
                summary="Searching for relevant external sources.",
                confidence="low",
                execution_trace_id=logger.trace_id,
            ),
            effective_raw_user_question,
        )
        initial_flow_result = {"route": "direct_web", "llm_call_count": 0}
        base_evidence_catalog = story_evidence_catalog
        notes.append("Explicit web request used the direct web route.")
        logger.completed(
            "Direct web route selected",
            parent_event_id=runtime_started.event_id,
            route="request_web_evidence",
        )
    else:
        try:
            initial = ensure_initial_analysis_result(
                await run_initial_analysis(
                    agent_prompt_context=agent_prompt_context,
                    raw_user_question=effective_raw_user_question,
                    event_log_path=(
                        str(event_log_path) if event_log_path is not None else None
                    ),
                    documentation_path=(
                        str(documentation_path) if documentation_path is not None else None
                    ),
                    analysis_context=analysis_context,
                    model=model,
                    runtime_logger=logger,
                    parent_event_id=runtime_started.event_id,
                ),
                raw_user_question=effective_raw_user_question,
            )
            initial_flow_result = initial.compatibility_dict()
            base_evidence_catalog = merge_runtime_evidence_catalogs(
                story_evidence_catalog,
                initial.evidence_catalog,
            )
            initial_answer = initial.normalized_answer
        except Exception as exc:
            answer = _failure_answer(
                effective_raw_user_question,
                f"Runtime failed before follow-up: {exc}",
            )
            logger.failed("Runtime failed", str(exc), parent_event_id=runtime_started.event_id)
            return assemble_runtime_result(
                logger=logger,
                export_trace_dir=export_trace_dir,
                user_input=effective_raw_user_question,
                initial_flow_result={},
                initial_answer=answer,
                final_answer=answer,
                runtime_status="failed",
                notes=[f"{type(exc).__name__}: {exc}"],
            )

    if not force_web_followup and (
        _question_is_policy_question(effective_raw_user_question)
        and not _question_explicitly_requests_external_context(effective_raw_user_question)
    ):
        initial_answer = _keep_internal_policy_question_local(
            initial_answer,
            has_documentation=any(
                record.origin == "process_documentation"
                for record in base_evidence_catalog.records
            ),
        )

    route = decide_runtime_route(
        initial_answer,
        allow_custom_analysis=allow_custom_function_generation,
    )
    next_step = _next_step(initial_answer)
    logger.completed(
        "Route selected",
        parent_event_id=runtime_started.event_id,
        route=route,
    )

    return await _execute_runtime_route(
        route=route,
        next_step=next_step,
        logger=logger,
        runtime_started_event_id=runtime_started.event_id,
        export_trace_dir=export_trace_dir,
        raw_user_question=effective_raw_user_question,
        initial_flow_result=initial_flow_result,
        initial_answer=initial_answer,
        base_evidence_catalog=base_evidence_catalog,
        notes=notes,
        response_language=response_language,
        model=model,
        proposal_store_path=proposal_store_path,
        web_evidence_provider=web_evidence_provider,
        custom_function_generation_decision=custom_function_generation_decision,
        custom_function_generation_decision_provider=custom_function_generation_decision_provider,
        auto_register_readonly_custom_function=auto_register_readonly_custom_function,
        execute_registered_custom_function_once=execute_registered_custom_function_once,
        custom_function_artifact_root=custom_function_artifact_root,
        event_log_path=event_log_path,
        analysis_context=analysis_context,
        cancellation_requested=cancellation_requested,
    )


async def _execute_runtime_route(
    *,
    route: RuntimeRoute,
    next_step: SupervisorNextStep,
    logger: RuntimeEventLogger,
    runtime_started_event_id: str,
    export_trace_dir: Path | None,
    raw_user_question: str,
    initial_flow_result: dict[str, Any],
    initial_answer: MultiAgentDiagnosisAnswer,
    base_evidence_catalog: RuntimeEvidenceCatalog,
    notes: list[str],
    response_language: Literal["English", "German"],
    model: str | None,
    proposal_store_path: Path,
    web_evidence_provider: WebEvidenceProvider | None,
    custom_function_generation_decision: RuntimeDecision | None,
    custom_function_generation_decision_provider: Callable[
        [CustomFunctionGenerationDecisionPrompt], RuntimeDecision
    ] | None,
    auto_register_readonly_custom_function: bool,
    execute_registered_custom_function_once: bool,
    custom_function_artifact_root: Path,
    event_log_path: str | Path | None,
    analysis_context: dict[str, Any] | None,
    cancellation_requested: Callable[[], bool] | None,
) -> ProcessIntelligenceRuntimeResult:
    if route in {"clarification", "partial"}:
        final_answer = _evidence_preserving_control_answer(
            initial_answer,
            evidence_catalog=base_evidence_catalog,
            route=route,
            response_language=response_language,
        )
        final_answer_context = build_final_answer_evidence_context(
            question=raw_user_question,
            initial_answer=final_answer,
            evidence_catalog=base_evidence_catalog,
            response_language=response_language,
        )
        runtime_status: RuntimeStatus = (
            "needs_clarification" if route == "clarification" else "partial"
        )
        notes.extend([f"control_route={route}", "grounding_outcome=insufficient_evidence"])
        logger.completed(
            "Clarification requested" if route == "clarification" else "Verified partial result returned",
            parent_event_id=runtime_started_event_id,
            route=next_step.value,
            evidence_count=len(base_evidence_catalog.records),
        )
        logger.completed("Runtime completed", parent_event_id=runtime_started_event_id)
        return assemble_runtime_result(
            logger=logger,
            export_trace_dir=export_trace_dir,
            user_input=raw_user_question,
            initial_flow_result=initial_flow_result,
            initial_answer=initial_answer,
            final_answer_context=final_answer_context,
            final_answer=final_answer,
            runtime_status=runtime_status,
            notes=notes,
        )

    if route == "approval_handoff":
        return _build_approval_pending_result(
            logger=logger,
            export_trace_dir=export_trace_dir,
            runtime_started_event_id=runtime_started_event_id,
            raw_user_question=raw_user_question,
            initial_flow_result=initial_flow_result,
            initial_answer=initial_answer,
            notes=notes,
            evidence_catalog=base_evidence_catalog,
            response_language=response_language,
        )

    if route in {"answer_now", "blocked"}:
        final_answer_context = build_final_answer_evidence_context(
            question=raw_user_question,
            initial_answer=initial_answer,
            evidence_catalog=base_evidence_catalog,
            response_language=response_language,
        )
        try:
            resolution = await _compose_grounded_runtime_answer(
                context=final_answer_context,
                model=model,
                logger=logger,
                parent_event_id=runtime_started_event_id,
                notes=notes,
            )
        except Exception as exc:
            logger.failed(
                "Final answer composer failed",
                str(exc),
                parent_event_id=runtime_started_event_id,
                agent_name="grounded_claim_composer_agent",
            )
            logger.failed(
                "Runtime failed",
                str(exc),
                parent_event_id=runtime_started_event_id,
            )
            return assemble_runtime_result(
                logger=logger,
                export_trace_dir=export_trace_dir,
                user_input=raw_user_question,
                initial_flow_result=initial_flow_result,
                initial_answer=initial_answer,
                final_answer_context=final_answer_context,
                final_answer=initial_answer,
                runtime_status="failed",
                notes=[*notes, f"{type(exc).__name__}: {exc}"],
            )
        final_answer = resolution.final_answer
        if _should_recover_with_web(
            question=raw_user_question,
            resolution=resolution,
            web_evidence_provider=web_evidence_provider,
        ):
            recovered_answer = _request_web_recovery(
                answer=initial_answer,
                question=raw_user_question,
                grounded_context=_web_recovery_context(
                    base_evidence_catalog,
                    fallback=final_answer.summary,
                ),
            )
            notes[:] = [
                note for note in notes
                if not note.startswith(("grounding_outcome=", "grounding_failure="))
            ]
            notes.append("Grounding validation requested one external evidence recovery.")
            logger.completed(
                "External evidence recovery selected",
                parent_event_id=runtime_started_event_id,
                route=SupervisorNextStep.REQUEST_WEB_EVIDENCE.value,
                output_summary="Grounded answer validation left the question unresolved.",
            )
            return await _execute_runtime_route(
                route="web_followup",
                next_step=SupervisorNextStep.REQUEST_WEB_EVIDENCE,
                logger=logger,
                runtime_started_event_id=runtime_started_event_id,
                export_trace_dir=export_trace_dir,
                raw_user_question=raw_user_question,
                initial_flow_result=initial_flow_result,
                initial_answer=recovered_answer,
                base_evidence_catalog=base_evidence_catalog,
                notes=notes,
                response_language=response_language,
                model=model,
                proposal_store_path=proposal_store_path,
                web_evidence_provider=web_evidence_provider,
                custom_function_generation_decision=custom_function_generation_decision,
                custom_function_generation_decision_provider=custom_function_generation_decision_provider,
                auto_register_readonly_custom_function=auto_register_readonly_custom_function,
                execute_registered_custom_function_once=execute_registered_custom_function_once,
                custom_function_artifact_root=custom_function_artifact_root,
                event_log_path=event_log_path,
                analysis_context=analysis_context,
                cancellation_requested=cancellation_requested,
            )
        logger.skipped(
            "Follow-up route skipped",
            parent_event_id=runtime_started_event_id,
            route="none",
            output_summary="Initial answer required no follow-up route.",
        )
        runtime_status: RuntimeStatus = "answered_without_followup"
        if final_answer.status == "blocked_by_risk":
            runtime_status = "blocked"
            logger.completed(
                "Action governance blocked",
                parent_event_id=runtime_started_event_id,
                route="blocked_by_risk",
                output_summary="Missing risk assessment; approval and simulation skipped.",
            )
        logger.completed("Runtime completed", parent_event_id=runtime_started_event_id)
        return assemble_runtime_result(
            logger=logger,
            export_trace_dir=export_trace_dir,
            user_input=raw_user_question,
            initial_flow_result=initial_flow_result,
            initial_answer=initial_answer,
            final_answer_context=final_answer_context,
            final_answer=final_answer,
            runtime_status=runtime_status,
            notes=notes,
        )

    if route == "failure":
        notes.append(f"Unsupported follow-up next_step: {next_step}")
        logger.skipped("Follow-up route skipped", parent_event_id=runtime_started_event_id, route=next_step.value)
        logger.completed("Runtime completed", parent_event_id=runtime_started_event_id)
        return assemble_runtime_result(
            logger=logger,
            export_trace_dir=export_trace_dir,
            user_input=raw_user_question,
            initial_flow_result=initial_flow_result,
            initial_answer=initial_answer,
            final_answer=initial_answer,
            runtime_status="blocked",
            notes=notes,
        )

    if route == "web_followup":
        policy = initial_answer.specialist_outputs.policy_retrieval
        selected_context = _web_recovery_context(base_evidence_catalog, fallback="")
        incomplete_request = (
            policy is None or not policy.web_evidence_request.needs_web_evidence
        )
        if incomplete_request or (
            selected_context and _question_needs_external_context(raw_user_question)
        ):
            initial_answer = _request_web_recovery(
                answer=initial_answer,
                question=raw_user_question,
                grounded_context=selected_context or initial_answer.summary,
                reason=(
                    "The supervisor selected external evidence but did not provide a complete "
                    "web evidence request. Traceory repaired the request from the selected finding."
                    if incomplete_request
                    else (
                        "The web evidence request was aligned to the selected Process Story "
                        "finding. External sources provide general context, not proof of this process."
                    )
                ),
            )
            notes.append("Web evidence request was aligned to selected evidence.")
            logger.completed(
                "Web evidence request contract repaired",
                parent_event_id=runtime_started_event_id,
                route=SupervisorNextStep.REQUEST_WEB_EVIDENCE.value,
            )

    followup_started = logger.started(
        "Follow-up route started",
        parent_event_id=runtime_started_event_id,
        route=next_step.value,
    )
    if route == "web_followup":
        logger.completed(
            "Web evidence requested",
            parent_event_id=followup_started.event_id,
            route=next_step.value,
            evidence_type="external_web",
        )
    if route in {"tool_proposal", "custom_analysis"}:
        logger.completed(
            "Tool proposal requested",
            parent_event_id=followup_started.event_id,
            route=next_step.value,
            proposal_id=None,
        )
    cancellation_setter = getattr(web_evidence_provider, "set_cancellation_check", None)
    if cancellation_setter is not None and cancellation_requested is not None:
        cancellation_setter(cancellation_requested)
    followup_result = await asyncio.to_thread(
        handle_multi_agent_follow_up_route,
        answer=initial_answer,
        proposal_store_path=proposal_store_path,
        web_evidence_provider=web_evidence_provider,
    )
    _log_followup_result(logger, followup_result, followup_started.event_id)

    if followup_result.status == "pending":
        logger.pending("Runtime completed", parent_event_id=runtime_started_event_id)
        return assemble_runtime_result(
            logger=logger,
            export_trace_dir=export_trace_dir,
            user_input=raw_user_question,
            initial_flow_result=initial_flow_result,
            initial_answer=initial_answer,
            followup_result=followup_result,
            final_answer=initial_answer,
            runtime_status="followup_pending",
            notes=notes,
        )

    if followup_result.status == "failed":
        logger.failed("Runtime failed", followup_result.message, parent_event_id=runtime_started_event_id)
        return assemble_runtime_result(
            logger=logger,
            export_trace_dir=export_trace_dir,
            user_input=raw_user_question,
            initial_flow_result=initial_flow_result,
            initial_answer=initial_answer,
            followup_result=followup_result,
            final_answer=initial_answer,
            runtime_status="failed",
            notes=notes,
        )

    final_answer_context = build_final_answer_evidence_context(
        question=raw_user_question,
        initial_answer=initial_answer,
        followup_result=followup_result,
        evidence_catalog=base_evidence_catalog,
        response_language=response_language,
    )
    if route == "web_followup":
        _log_final_answer_context(
            logger=logger,
            parent_event_id=followup_started.event_id,
            followup_result=followup_result,
            context=final_answer_context,
        )
        if _web_evidence_status(followup_result) == "no_results":
            final_answer = _web_no_results_answer(
                initial_answer,
                response_language=response_language,
            )
            notes.append("web_evidence_no_results")
            logger.completed(
                "Web search returned no usable sources",
                parent_event_id=followup_started.event_id,
                route=next_step.value,
                metadata={"llm_call_count_after_search": 0},
            )
        else:
            try:
                if initial_flow_result.get("route") == "direct_web":
                    resolution = build_evidence_only_resolution(final_answer_context)
                    _append_grounding_notes(notes, resolution)
                    notes.append("llm_call_count=0")
                    logger.completed(
                        "Evidence-only web answer completed",
                        parent_event_id=followup_started.event_id,
                        route="direct_web",
                        metadata={"llm_call_count_after_search": 0},
                    )
                else:
                    resolution = await _compose_grounded_runtime_answer(
                        context=final_answer_context,
                        model=model,
                        logger=logger,
                        parent_event_id=followup_started.event_id,
                        notes=notes,
                    )
                final_answer = resolution.final_answer
            except Exception as exc:
                logger.failed("Final answer composer failed", str(exc), parent_event_id=followup_started.event_id, agent_name="grounded_claim_composer_agent")
                logger.failed("Runtime failed", str(exc), parent_event_id=runtime_started_event_id)
                return assemble_runtime_result(
                    logger=logger,
                    export_trace_dir=export_trace_dir,
                    user_input=raw_user_question,
                    initial_flow_result=initial_flow_result,
                    initial_answer=initial_answer,
                    followup_result=followup_result,
                    final_answer_context=final_answer_context,
                    final_answer=initial_answer,
                    runtime_status="failed",
                    notes=[*notes, f"{type(exc).__name__}: {exc}"],
                )
    else:
        final_answer = _tool_proposal_control_answer(initial_answer, response_language)
        notes.append("Tool proposal was stored for review only; no tool was registered or executed.")
        custom_artifact = None
        custom_execution_result = None
        if route == "custom_analysis":
            custom_function_generation_decision = _custom_generation_decision(
                followup_result=followup_result,
                decision=custom_function_generation_decision,
                provider=custom_function_generation_decision_provider,
            )
            custom_artifact, custom_execution_result = await execute_custom_analysis_followup(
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
            if custom_execution_result is not None:
                followup_result.metadata["custom_execution_result"] = (
                    custom_execution_result.model_dump(mode="python")
                )
            custom_catalog = build_custom_analysis_evidence_catalog(
                execution_result=custom_execution_result,
                implementation_sha256=(
                    custom_artifact.implementation_sha256
                    if custom_artifact is not None
                    else None
                ),
                analysis_context=analysis_context,
            )
            final_answer_context = build_final_answer_evidence_context(
                question=raw_user_question,
                initial_answer=initial_answer,
                followup_result=followup_result,
                evidence_catalog=merge_runtime_evidence_catalogs(
                    final_answer_context.evidence_catalog,
                    custom_catalog,
                ),
                response_language=response_language,
            )
            if custom_catalog.records:
                resolution = await _compose_grounded_runtime_answer(
                    context=final_answer_context,
                    model=model,
                    logger=logger,
                    parent_event_id=followup_started.event_id,
                    notes=notes,
                )
                final_answer = resolution.final_answer
                notes.append("Custom read-only function executed once as event_log evidence.")
            elif custom_function_generation_decision == "reject":
                notes.append("Custom function generation was rejected; proposal remained stored only.")
            else:
                notes.append("Custom function generation was skipped or failed; proposal remained stored only.")
        if final_answer.status == "needs_tool_proposal":
            final_answer_context = build_final_answer_evidence_context(
                question=raw_user_question,
                initial_answer=final_answer,
                followup_result=followup_result,
                evidence_catalog=base_evidence_catalog,
                response_language=response_language,
            )
        _log_final_answer_context(
            logger=logger,
            parent_event_id=followup_started.event_id,
            followup_result=followup_result,
            context=final_answer_context,
        )

    runtime_status = "answered_after_followup"
    if final_answer.status == "blocked_by_risk":
        runtime_status = "blocked"
        logger.completed(
            "Action governance blocked",
            parent_event_id=runtime_started_event_id,
            route="blocked_by_risk",
            output_summary="Final answer action lacked a risk assessment.",
        )
    logger.completed("Runtime completed", parent_event_id=runtime_started_event_id)
    return assemble_runtime_result(
        logger=logger,
        export_trace_dir=export_trace_dir,
        user_input=raw_user_question,
        initial_flow_result=initial_flow_result,
        initial_answer=initial_answer,
        followup_result=followup_result,
        final_answer_context=final_answer_context,
        final_answer=final_answer,
        runtime_status=runtime_status,
        notes=notes,
        custom_function_artifact=custom_artifact if next_step == SupervisorNextStep.STORE_TOOL_PROPOSAL else None,
        custom_execution_result=custom_execution_result if next_step == SupervisorNextStep.STORE_TOOL_PROPOSAL else None,
    )


def _evidence_preserving_control_answer(
    answer: MultiAgentDiagnosisAnswer,
    *,
    evidence_catalog: RuntimeEvidenceCatalog,
    route: Literal["clarification", "partial"],
    response_language: Literal["English", "German"],
) -> MultiAgentDiagnosisAnswer:
    facts = []
    for record in evidence_catalog.records:
        text = deterministic_record_text(record)
        if text and text not in facts:
            facts.append(text)
        if len(facts) == 2:
            break

    if route == "clarification":
        question = _smallest_clarification_question(answer, response_language)
        if facts:
            summary = (
                f"Confirmed so far: {' '.join(facts)} To continue: {question}"
                if response_language != "German"
                else f"Bisher bestätigt: {' '.join(facts)} Bitte klären Sie: {question}"
            )
        else:
            summary = (
                f"One detail is needed before Traceory can answer reliably: {question}"
                if response_language != "German"
                else f"Für eine verlässliche Antwort fehlt eine Angabe: {question}"
            )
        return answer.model_copy(update={
            "status": "needs_clarification",
            "summary": summary,
            "process_finding": None,
            "policy_finding": None,
            "next_step": SupervisorNextStep.ASK_CLARIFICATION,
            "final_answer_ready": False,
            "analysis_plan": {**answer.analysis_plan, "route": "clarification"},
            "evidence_context": {"evidence_ids": [record.reference.evidence_id for record in evidence_catalog.records]},
        })

    summary = (
        f"Confirmed from the available evidence: {' '.join(facts)} "
        "Traceory could not verify a reliable conclusion beyond these facts."
        if facts and response_language != "German"
        else (
            f"Aus den verfügbaren Nachweisen bestätigt: {' '.join(facts)} "
            "Darüber hinaus konnte Traceory keine verlässliche Schlussfolgerung belegen."
            if facts
            else (
                "The available evidence is not enough for a reliable answer."
                if response_language != "German"
                else "Die verfügbaren Nachweise reichen für eine verlässliche Antwort nicht aus."
            )
        )
    )
    return answer.model_copy(update={
        "status": "answered",
        "summary": summary,
        "process_finding": None,
        "policy_finding": None,
        "confidence": "low",
        "next_step": SupervisorNextStep.ANSWER_NOW,
        "final_answer_ready": True,
        "analysis_plan": {**answer.analysis_plan, "route": "partial"},
        "evidence_context": {"evidence_ids": [record.reference.evidence_id for record in evidence_catalog.records]},
    })


def _smallest_clarification_question(
    answer: MultiAgentDiagnosisAnswer,
    response_language: Literal["English", "German"],
) -> str:
    specialists = (
        answer.specialist_outputs.process_analysis,
        answer.specialist_outputs.policy_retrieval,
    )
    for specialist in specialists:
        request = getattr(specialist, "clarification_request", None)
        if request and request.needs_clarification and request.question:
            return request.question.strip()
    if answer.missing_items:
        item = answer.missing_items[0].strip().rstrip(".?")
        return (
            f"Please specify {item}."
            if response_language != "German"
            else f"Bitte geben Sie {item} an."
        )
    return (
        "Which scope or definition should Traceory use?"
        if response_language != "German"
        else "Welchen Umfang oder welche Definition soll Traceory verwenden?"
    )


def _build_approval_pending_result(
    *,
    logger: RuntimeEventLogger,
    export_trace_dir: Path | None,
    runtime_started_event_id: str,
    raw_user_question: str,
    initial_flow_result: dict[str, Any],
    initial_answer: MultiAgentDiagnosisAnswer,
    notes: list[str],
    evidence_catalog: RuntimeEvidenceCatalog,
    response_language: Literal["English", "German"],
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

    logger.pending(
        "Approval required",
        parent_event_id=runtime_started_event_id,
        route=SupervisorNextStep.REQUEST_HUMAN_APPROVAL.value,
        output_summary="Application-layer approval handoff required.",
    )
    final_answer = _approval_control_answer(initial_answer, response_language)
    notes.append("Approval handoff required; no approval request has been stored by the core runtime.")
    logger.pending("Runtime completed", parent_event_id=runtime_started_event_id)
    return assemble_runtime_result(
        logger=logger,
        export_trace_dir=export_trace_dir,
        user_input=raw_user_question,
        initial_flow_result=initial_flow_result,
        initial_answer=initial_answer,
        final_answer_context=FinalAnswerEvidenceContext(
            question=raw_user_question,
            initial_answer=final_answer,
            evidence_catalog=evidence_catalog,
            ready_for_final_answer=False,
            missing_items=["human approval request"],
            response_language=response_language,
        ),
        final_answer=final_answer,
        runtime_status="approval_pending",
        notes=notes,
        approval_required=True,
        approval_request=None,
        approval_decision=None,
    )


async def _resolve_final_answer(
    context: FinalAnswerEvidenceContext,
    model: str | None,
) -> GroundedFinalAnswerResolution:
    if model:
        return await resolve_grounded_final_answer_from_context(context, model=model)
    return await resolve_grounded_final_answer_from_context(context)


async def _compose_grounded_runtime_answer(
    *,
    context: FinalAnswerEvidenceContext,
    model: str | None,
    logger: RuntimeEventLogger,
    parent_event_id: str,
    notes: list[str],
) -> GroundedFinalAnswerResolution:
    compose_started = logger.started(
        "Final answer composer started",
        parent_event_id=parent_event_id,
        agent_name="grounded_claim_composer_agent",
    )
    resolution = await _resolve_final_answer(context, model)
    _append_grounding_notes(notes, resolution)
    logger.completed(
        "Final answer composer completed",
        parent_event_id=compose_started.event_id,
        agent_name="grounded_claim_composer_agent",
        output_summary=f"status={resolution.final_answer.status}",
        metadata=_grounding_resolution_metadata(resolution),
    )
    return resolution


def _append_grounding_notes(
    notes: list[str],
    resolution: GroundedFinalAnswerResolution,
) -> None:
    markers = [grounding_outcome_note(resolution.mode)]
    if resolution.failure_code is not None:
        markers.append(grounding_failure_note(resolution.failure_code))
    for marker in markers:
        if marker not in notes:
            notes.append(marker)


def _grounding_resolution_metadata(
    resolution: GroundedFinalAnswerResolution,
) -> dict[str, Any]:
    return {
        "grounding_outcome": resolution.mode,
        "claim_count": resolution.generated_claim_count,
        "accepted_claim_count": resolution.accepted_claim_count,
        "rejected_claim_count": resolution.rejected_claim_count,
        "grounding_issue_count": resolution.grounding_issue_count,
        "grounding_failure_code": resolution.failure_code,
        "composer_agent_call_count": resolution.composer_agent_call_count,
    }


def _validated_optional_evidence_catalog(
    value: RuntimeEvidenceCatalog | dict[str, Any] | None,
    *,
    warning: str,
) -> RuntimeEvidenceCatalog:
    if value is None:
        return RuntimeEvidenceCatalog()
    if isinstance(value, RuntimeEvidenceCatalog):
        return value.model_copy(deep=True)
    try:
        return RuntimeEvidenceCatalog.model_validate(value)
    except Exception:
        return RuntimeEvidenceCatalog(warnings=[warning])


def _evidence_catalog_counts(
    catalog: RuntimeEvidenceCatalog,
) -> dict[str, int]:
    return {
        "event_log_record_count": sum(
            record.reference.source_type == "event_log" for record in catalog.records
        ),
        "process_documentation_record_count": sum(
            record.reference.source_type == "process_documentation"
            for record in catalog.records
        ),
        "external_web_record_count": sum(
            record.reference.source_type == "external_web" for record in catalog.records
        ),
        "process_story_record_count": sum(
            record.origin == "process_story" for record in catalog.records
        ),
        "custom_analysis_record_count": sum(
            record.origin == "custom_analysis" for record in catalog.records
        ),
    }


def _log_final_answer_context(
    *,
    logger: RuntimeEventLogger,
    parent_event_id: str,
    followup_result: FollowUpRouteResult,
    context: FinalAnswerEvidenceContext,
) -> None:
    prompt_evidence = build_final_answer_prompt_payload(context)["evidence_catalog"]
    logger.completed(
        "Final answer context built",
        parent_event_id=parent_event_id,
        evidence_type="external_web" if context.external_web_evidence else None,
        metadata={
            "external_web_items": _web_item_count(followup_result),
            "evidence_record_count": len(context.evidence_catalog.records),
            **_evidence_catalog_counts(context.evidence_catalog),
            "evidence_warning_count": len(context.evidence_catalog.warnings),
            "prompt_evidence_record_count": prompt_evidence["included_record_count"],
            "prompt_evidence_truncated": (
                prompt_evidence["omitted_record_count"] > 0
                or any(
                    record["payload_truncated"]
                    for record in prompt_evidence["records"]
                )
            ),
        },
    )


def _next_step(answer: MultiAgentDiagnosisAnswer) -> SupervisorNextStep:
    if isinstance(answer.next_step, SupervisorNextStep):
        return answer.next_step
    return SupervisorNextStep(answer.next_step)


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


def _approval_control_answer(
    answer: MultiAgentDiagnosisAnswer,
    response_language: Literal["English", "German"],
) -> MultiAgentDiagnosisAnswer:
    summary = (
        "Vor der vorgeschlagenen Simulation ist eine Freigabe erforderlich. "
        "Es wurde weder eine Simulation noch eine Produktivaktion ausgeführt."
        if response_language == "German"
        else "Human approval is required before the proposed simulation. "
        "No simulation or production action has been executed."
    )
    return answer.model_copy(
        update={
            "status": "approval_pending",
            "summary": summary,
            "process_finding": None,
            "policy_finding": None,
            "recommended_next_check": None,
            "next_step": SupervisorNextStep.REQUEST_HUMAN_APPROVAL,
            "final_answer_ready": False,
        }
    )


def _tool_proposal_control_answer(
    answer: MultiAgentDiagnosisAnswer,
    response_language: Literal["English", "German"],
) -> MultiAgentDiagnosisAnswer:
    summary = (
        "Die vorhandenen schreibgeschützten Analysefunktionen reichen für diese Frage "
        "nicht aus. Ein Vorschlag wurde zur Prüfung gespeichert. Es wurde kein Code "
        "erzeugt und die Analyse nicht erneut ausgeführt."
        if response_language == "German"
        else "The current read-only analysis capabilities are not sufficient to answer "
        "this question. A capability proposal was saved for review. No code was generated "
        "and the analysis was not rerun."
    )
    return answer.model_copy(
        update={
            "status": "needs_tool_proposal",
            "summary": summary,
            "process_finding": None,
            "policy_finding": None,
            "recommended_next_check": None,
            "proposed_action": None,
            "risk_assessment": None,
            "next_step": SupervisorNextStep.STORE_TOOL_PROPOSAL,
            "final_answer_ready": False,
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


def _failure_answer(raw_user_question: str, reason: str) -> MultiAgentDiagnosisAnswer:
    return MultiAgentDiagnosisAnswer(
        status="needs_clarification",
        summary=reason,
        recommended_next_check=raw_user_question,
        confidence="low",
        execution_trace_id="runtime_failed",
        next_step=SupervisorNextStep.ANSWER_NOW,
        final_answer_ready=True,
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


def _web_item_count(followup_result: FollowUpRouteResult | None) -> int:
    if followup_result is None:
        return 0
    result = followup_result.metadata.get("web_evidence_result") or {}
    return len(result.get("items", [])) if isinstance(result, dict) else 0


def _web_evidence_status(followup_result: FollowUpRouteResult | None) -> str | None:
    if followup_result is None:
        return None
    result = followup_result.metadata.get("web_evidence_result") or {}
    return result.get("status") if isinstance(result, dict) else None


def _web_no_results_answer(
    initial_answer: MultiAgentDiagnosisAnswer,
    *,
    response_language: str,
) -> MultiAgentDiagnosisAnswer:
    summary = (
        "No usable web sources were found, so Traceory cannot add external evidence to this "
        "answer. Narrow the search by country, industry, or time period and try again. The "
        "current process log was not treated as proof of an external benchmark."
        if response_language != "German"
        else (
            "Es wurden keine verwendbaren Webquellen gefunden. Daher kann Traceory diese "
            "Antwort nicht mit externen Nachweisen ergänzen. Grenzen Sie die Suche nach Land, "
            "Branche oder Zeitraum ein und versuchen Sie es erneut."
        )
    )
    return initial_answer.model_copy(update={
        "status": "answered",
        "summary": summary,
        "confidence": "low",
        "final_answer_ready": True,
        "next_step": SupervisorNextStep.ANSWER_NOW,
    })


def _force_web_followup(
    answer: MultiAgentDiagnosisAnswer,
    question: str | None = None,
) -> MultiAgentDiagnosisAnswer:
    return _request_web_recovery(
        answer=answer,
        question=question or answer.summary,
        grounded_context="",
        reason="Forced demo scenario requested external evidence.",
    )


def _should_recover_with_web(
    *,
    question: str,
    resolution: GroundedFinalAnswerResolution,
    web_evidence_provider: WebEvidenceProvider | None,
) -> bool:
    if web_evidence_provider is None or resolution.failure_code != "validation_failed":
        return False
    return _question_needs_external_context(question)


def _question_needs_external_context(question: str) -> bool:
    normalized = question.strip().casefold()
    if _question_requests_internal_policy(question):
        return False
    causal_question = normalized.startswith(
        ("why", "what caused", "warum", "wieso", "weshalb", "왜", "무엇 때문에")
    ) or any(
        term in normalized
        for term in ("root cause", "contributing factor", "reason for", "원인", "이유")
    )
    return causal_question or _question_explicitly_requests_external_context(question)


def _question_requests_internal_policy(question: str) -> bool:
    normalized = question.strip().casefold()
    internal_terms = (
        "our ",
        "internal",
        "company",
        "documented",
        "attached",
        "uploaded",
        "organization's",
        "organisation's",
        "unsere",
        "intern",
        "우리",
        "내부",
        "사내",
        "회사",
        "첨부",
        "업로드",
    )
    return any(term in normalized for term in internal_terms) and _question_is_policy_question(
        question
    )


def _question_is_policy_question(question: str) -> bool:
    normalized = question.strip().casefold()
    return any(
        term in normalized
        for term in (
        "sla",
        "service level",
        "policy",
        "standard",
        "target time",
        "vorgabe",
        "richtlinie",
        "정책",
        "규정",
        "기준",
        "목표 시간",
        )
    )


def _question_explicitly_requests_external_context(question: str) -> bool:
    normalized = question.strip().casefold()
    return any(
        term in normalized
        for term in (
            "search the web",
            "web source",
            "internet",
            "external",
            "public",
            "industry",
            "benchmark",
            "current law",
            "current legal",
            "official source",
            "regulation",
            "similar businesses",
            "webquelle",
            "öffentlich",
            "branchenbenchmark",
            "웹",
            "외부",
            "공개",
            "업계",
            "벤치마크",
            "현행법",
        )
    )


def _keep_internal_policy_question_local(
    answer: MultiAgentDiagnosisAnswer,
    *,
    has_documentation: bool,
) -> MultiAgentDiagnosisAnswer:
    if answer.next_step != SupervisorNextStep.REQUEST_WEB_EVIDENCE:
        return answer
    note = (
        "The attached internal document is the only valid source for this internal rule; "
        "public web sources were not used."
        if has_documentation
        else (
            "No policy document attached to the selected log answered this internal question. "
            "Public web sources cannot define the organization's internal rule."
        )
    )
    policy = answer.specialist_outputs.policy_retrieval or PolicyRetrievalResult(
        status="completed" if has_documentation else "no_relevant_policy_found"
    )
    policy = policy.model_copy(
        update={
            "status": "completed" if has_documentation else "no_relevant_policy_found",
            "notes": note,
            "web_evidence_request": WebEvidenceRequest(),
        }
    )
    outputs = answer.specialist_outputs.model_copy(update={"policy_retrieval": policy})
    return answer.model_copy(
        update={
            "status": "answered",
            "summary": answer.summary if has_documentation else note,
            "policy_finding": answer.policy_finding if has_documentation else note,
            "next_step": SupervisorNextStep.ANSWER_NOW,
            "final_answer_ready": True,
            "missing_items": (
                answer.missing_items
                if has_documentation
                else ["Upload or attach the internal policy/SLA document for this log."]
            ),
            "specialist_outputs": outputs,
        }
    )


def _request_web_recovery(
    *,
    answer: MultiAgentDiagnosisAnswer,
    question: str,
    grounded_context: str,
    reason: str = (
        "The internal evidence did not support a complete answer. External sources may "
        "provide general causes or public benchmarks, but not proof of this process."
    ),
) -> MultiAgentDiagnosisAnswer:
    normalized = question.casefold()
    standard_question = any(
        term in normalized
        for term in (
            "sla",
            "service level",
            "benchmark",
            "standard",
            "regulation",
            "policy",
            "richtwert",
            "zielzeit",
            "vorgabe",
            "regelung",
            "기준",
            "규정",
            "목표 시간",
        )
    )
    objective = (
        "Find an official public or reputable industry processing-time benchmark relevant to: "
        if standard_question
        else "Find reputable external sources on common contributing factors and any applicable public benchmarks relevant to: "
    ) + question.strip()
    if grounded_context.strip():
        objective += f" Verified internal context: {' '.join(grounded_context.split())[:800]}"
    policy = answer.specialist_outputs.policy_retrieval or PolicyRetrievalResult(
        status="needs_web_evidence",
        notes=reason,
    )
    policy = policy.model_copy(
        update={
            "status": "needs_web_evidence",
            "notes": reason,
            "web_evidence_request": WebEvidenceRequest(
                needs_web_evidence=True,
                search_objective=objective,
                why_internal_evidence_is_insufficient=reason,
                required_source_type=(
                    "official public policy, regulatory, or reputable industry source"
                    if standard_question
                    else "reputable operational, public policy, or industry source"
                ),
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


def _web_recovery_context(
    evidence_catalog: RuntimeEvidenceCatalog,
    *,
    fallback: str,
) -> str:
    fragments: list[str] = []
    story_labels: list[str] = []
    for record in evidence_catalog.records:
        if record.origin != "process_story" or not isinstance(record.payload, dict):
            continue
        for value in (record.reference.label, record.reference.value):
            if isinstance(value, str) and value.strip():
                story_labels.append(" ".join(value.split()))
        contexts = record.payload.get("contexts", [])
        if "active_finding" in record.payload.get("selection_roles", []) and contexts:
            contexts = contexts[:1]
        for context in contexts:
            if not isinstance(context, dict) or context.get("context_type") != "finding":
                continue
            for key in ("title", "observed_fact"):
                value = context.get(key)
                if isinstance(value, str) and value.strip():
                    fragments.append(" ".join(value.split()))
    selected_finding_context = " | ".join(dict.fromkeys(fragments))
    reference_context = " | ".join(dict.fromkeys(story_labels))
    return (selected_finding_context or reference_context)[:1200] or fallback
