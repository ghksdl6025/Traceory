import asyncio
import json
import re
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any, Callable, Awaitable, Literal

from pydantic import BaseModel

from process_app.config import settings
from process_app.schemas.api_runtime import (
    RuntimeQueryOptions,
    RuntimeQueryRequest,
    RuntimeQueryResponse,
)
from process_app.schemas.api_runs import RunResultResponse
from process_app.services.conversation_service import ConversationService
from process_app.services.app_settings_service import AppSettingsService
from process_app.services.analysis_cache import AnalysisCache
from process_app.services.log_service import LogService
from process_app.services.log_profile_service import LogProfileService
from process_app.services.document_service import DocumentService
from process_app.services.deterministic_answer_service import answer_deterministically
from process_app.services.deterministic_policy_service import evaluate_policy_compliance
from process_app.services.question_intent import (
    asks_cause,
    asks_explicit_web,
    asks_internal_policy,
    asks_interpretation,
    asks_prediction,
    asks_policy_compliance,
    asks_unsafe_mutation,
    is_vague_process_question,
    needs_legal_jurisdiction,
    requires_dedicated_route,
    story_fallback_intent,
)
from process_app.services.process_story_service import ProcessStoryError, ProcessStoryService
from process_app.services.runtime_story_evidence import (
    build_selected_story_evidence_catalog,
)
from process_app.services.runtime_failure import (
    classify_runtime_failure,
    classify_runtime_failure_payload,
    runtime_failure_presentation,
)
from process_app.services.run_service import RunService
from process_app.services.run_cancellation import register_run_task, unregister_run_task
from process_app.services.approval_service import ApprovalService
from process_app.services.artifact_service import ArtifactService

# The API layer intentionally keeps the core runtime import in this file only.
from orchestration.process_intelligence_runtime import (
    ProcessIntelligenceRuntimeResult,
    run_process_intelligence_runtime,
)
from orchestration.final_answer_context import build_final_answer_evidence_context
from orchestration.final_answer_composer import (
    deterministic_record_text,
    resolve_grounded_final_answer_from_context,
)
from orchestration.runtime_event_log import RuntimeEventLogger
from orchestration.runtime_evidence_normalizer import merge_runtime_evidence_catalogs
from pi_schemas.multi_agent import MultiAgentDiagnosisAnswer
from pi_schemas.evidence import EvidenceRef
from pi_schemas.runtime_evidence import (
    RuntimeEvidenceCatalog,
    RuntimeEvidenceRecord,
)
from pi_schemas.grounded_claims import (
    grounding_failure_note,
    grounding_outcome_from_notes,
    grounding_outcome_note,
)
from tools.process_mining_core import ordered_events
from tools.rag_retriever import chunk_markdown_by_heading


def _continue_vague_process_question(
    request: RuntimeQueryRequest,
    conversations: ConversationService,
) -> RuntimeQueryRequest:
    """Attach a short clarification reply to the vague question it answers."""
    if not request.conversation_id:
        return request
    messages = conversations.recent(request.conversation_id, limit=6)
    if len(messages) < 3 or messages[-1].role != "user":
        return request
    clarification = messages[-2]
    if clarification.role != "assistant" or clarification.status != "needs_clarification":
        return request
    previous = next(
        (message for message in reversed(messages[:-2]) if message.role == "user"),
        None,
    )
    if previous is None or not is_vague_process_question(previous.text):
        return request
    target = request.question.strip()
    if not target or len(target) > 200:
        return request
    return request.model_copy(update={
        "question": f"{previous.text.rstrip()} Target: {target}",
    })


class StorySelectionChanged(ValueError):
    """The UI selection no longer belongs to the current Story projection."""


@dataclass(frozen=True)
class ResolvedStoryRuntimeContext:
    prompt_context: dict[str, Any]
    evidence_catalog: RuntimeEvidenceCatalog

    def __getitem__(self, key: str) -> Any:
        return self.prompt_context[key]


class _GroundedAnswerSnapshot(BaseModel):
    mode: Literal["grounded", "degraded", "insufficient_evidence"]
    final_answer: MultiAgentDiagnosisAnswer
    failure_code: str | None = None
    generated_claim_count: int = 0
    accepted_claim_count: int = 0
    rejected_claim_count: int = 0
    grounding_issue_count: int = 0


class RuntimeService:
    def __init__(
        self,
        run_service: RunService | None = None,
        log_service: LogService | None = None,
        conversation_service: ConversationService | None = None,
        approval_service: ApprovalService | None = None,
        artifact_service: ArtifactService | None = None,
    ) -> None:
        self.artifact_service = (
            artifact_service
            or getattr(run_service, "artifact_service", None)
            or ArtifactService()
        )
        self.run_service = run_service or RunService(artifact_service=self.artifact_service)
        self.run_service.artifact_service = self.artifact_service
        self.log_service = log_service or LogService()
        self.conversation_service = conversation_service or ConversationService()
        self.approval_service = approval_service or ApprovalService(run_service=self.run_service)

    async def submit_runtime_query(
        self,
        request: RuntimeQueryRequest,
        background_scheduler: Callable[[Callable[..., Awaitable[None]], str, RuntimeQueryRequest], None] | None = None,
    ) -> RuntimeQueryResponse:
        uploaded_log = self.log_service.get_log(request.log_id)
        if uploaded_log is None:
            raise ValueError("Log not found")

        conversation_id = request.conversation_id or self.conversation_service.create_conversation()
        self.conversation_service.append(conversation_id, role="user", text=request.question)
        request = request.model_copy(update={"conversation_id": conversation_id})
        run = self.run_service.create_run(
            log_id=request.log_id,
            question=request.question,
            options=request.options.model_dump(mode="json", exclude_none=True),
        )
        run_id = run.run_id

        if request.execution_mode == "background":
            if background_scheduler is None:
                raise ValueError("Background scheduler is required for background execution.")
            background_scheduler(self.execute_runtime_run, run_id, request)
            return _response(
                self.run_service.get_run_result(run_id),
                polling_url=f"/api/runs/{run_id}",
                conversation_id=conversation_id,
            )

        await self.execute_runtime_run(run_id, request)
        return _response(self.run_service.get_run_result(run_id), conversation_id=conversation_id)

    async def execute_runtime_run(
        self,
        run_id: str,
        request: RuntimeQueryRequest,
    ) -> None:
        register_run_task(run_id)
        uploaded_log = self.log_service.get_log(request.log_id)
        if uploaded_log is None:
            self.run_service.fail_run(run_id, "Log not found", error_type="ValueError")
            unregister_run_task(run_id)
            return

        request = _continue_vague_process_question(request, self.conversation_service)

        if self.run_service.cancellation_requested(run_id):
            self.run_service.cancel_run(run_id)
            unregister_run_task(run_id)
            return

        self.run_service.mark_run_running(run_id)
        try:
            app_settings = AppSettingsService()
            options = request.options
            web_mode = options.web_evidence_mode
            web_enabled = web_mode != "disabled"
            force_web_followup = web_mode == "required" or (
                web_enabled and asks_explicit_web(request.question)
            )
            web_provider = _build_web_evidence_provider(web_enabled)
            runtime_logger = RuntimeEventLogger(
                event_sink=lambda event: self.run_service.append_run_event(
                    run_id,
                    event.model_dump(mode="json"),
                )
            )
            fast_result = _deterministic_fast_runtime_result(
                request,
                uploaded_log,
                runtime_logger,
            )
            if fast_result is not None:
                payload = _user_safe_runtime_payload(
                    fast_result.model_dump(mode="json"),
                    request,
                )
                self.run_service.complete_run(run_id, payload)
                answer = (payload.get("final_answer") or {}).get("summary")
                if request.conversation_id and answer:
                    self.conversation_service.append(
                        request.conversation_id,
                        role="assistant",
                        text=answer,
                        run_id=run_id,
                        status=payload.get("runtime_status"),
                    )
                return
            try:
                resolved_story = _resolve_story_selection(options, request.log_id)
            except StorySelectionChanged:
                recovery = _story_selection_recovery_runtime_result(request, runtime_logger)
                payload = _user_safe_runtime_payload(
                    recovery.model_dump(mode="json"),
                    request,
                )
                self.run_service.complete_run(run_id, payload)
                answer = (payload.get("final_answer") or {}).get("summary")
                if request.conversation_id and answer:
                    self.conversation_service.append(
                        request.conversation_id,
                        role="assistant",
                        text=answer,
                        run_id=run_id,
                        status=payload.get("runtime_status"),
                    )
                return
            if isinstance(resolved_story, ResolvedStoryRuntimeContext):
                story_selection = resolved_story.prompt_context
                story_evidence_catalog = resolved_story.evidence_catalog
            else:  # Compatibility for injected resolvers.
                story_selection = resolved_story
                story_evidence_catalog = None
            documentation_path = DocumentService().corpus_path(request.log_id)
            compliance_result = _policy_compliance_fast_runtime_result(
                request,
                runtime_logger,
                documentation_path=documentation_path,
                event_log_path=Path(uploaded_log.stored_path).resolve(),
                source_filename=uploaded_log.original_filename,
            )
            if compliance_result is not None:
                payload = _user_safe_runtime_payload(
                    compliance_result.model_dump(mode="json"),
                    request,
                )
                self.run_service.complete_run(run_id, payload)
                answer = (payload.get("final_answer") or {}).get("summary")
                if request.conversation_id and answer:
                    self.conversation_service.append(
                        request.conversation_id,
                        role="assistant",
                        text=answer,
                        run_id=run_id,
                        status=payload.get("runtime_status"),
                    )
                return
            document_result = _document_fast_runtime_result(
                request,
                runtime_logger,
                documentation_path=documentation_path,
            )
            if document_result is not None:
                payload = _user_safe_runtime_payload(
                    document_result.model_dump(mode="json"),
                    request,
                )
                self.run_service.complete_run(run_id, payload)
                answer = (payload.get("final_answer") or {}).get("summary")
                if request.conversation_id and answer:
                    self.conversation_service.append(
                        request.conversation_id,
                        role="assistant",
                        text=answer,
                        run_id=run_id,
                        status=payload.get("runtime_status"),
                    )
                return
            guardrail_result = _local_guardrail_runtime_result(
                request,
                runtime_logger,
                has_documentation=documentation_path is not None,
            )
            if guardrail_result is not None:
                payload = _user_safe_runtime_payload(
                    guardrail_result.model_dump(mode="json"),
                    request,
                )
                self.run_service.complete_run(run_id, payload)
                answer = (payload.get("final_answer") or {}).get("summary")
                if request.conversation_id and answer:
                    self.conversation_service.append(
                        request.conversation_id,
                        role="assistant",
                        text=answer,
                        run_id=run_id,
                        status=payload.get("runtime_status"),
                    )
                return
            if force_web_followup and web_provider is None:
                unavailable_result = _web_unavailable_runtime_result(request, runtime_logger)
                payload = _user_safe_runtime_payload(
                    unavailable_result.model_dump(mode="json"),
                    request,
                )
                self.run_service.complete_run(run_id, payload)
                answer = (payload.get("final_answer") or {}).get("summary")
                if request.conversation_id and answer:
                    self.conversation_service.append(
                        request.conversation_id,
                        role="assistant",
                        text=answer,
                        run_id=run_id,
                        status=payload.get("runtime_status"),
                    )
                return
            cause_result = _deterministic_cause_boundary_runtime_result(
                request,
                uploaded_log,
                runtime_logger,
                selected_story_catalog=story_evidence_catalog,
            )
            if cause_result is not None:
                payload = _user_safe_runtime_payload(cause_result.model_dump(mode="json"), request)
                self.run_service.complete_run(run_id, payload)
                answer = (payload.get("final_answer") or {}).get("summary")
                if request.conversation_id and answer:
                    self.conversation_service.append(
                        request.conversation_id,
                        role="assistant",
                        text=answer,
                        run_id=run_id,
                        status=payload.get("runtime_status"),
                    )
                return
            if not app_settings.get().ai_enabled:
                unavailable_result = _ai_unavailable_runtime_result(request, runtime_logger)
                payload = _user_safe_runtime_payload(
                    unavailable_result.model_dump(mode="json"),
                    request,
                )
                self.run_service.complete_run(run_id, payload)
                answer = (payload.get("final_answer") or {}).get("summary")
                if request.conversation_id and answer:
                    self.conversation_service.append(
                        request.conversation_id,
                        role="assistant",
                        text=answer,
                        run_id=run_id,
                        status=payload.get("runtime_status"),
                    )
                return
            try:
                single_call_result = await asyncio.wait_for(
                    _single_call_runtime_result(
                        request,
                        uploaded_log,
                        runtime_logger,
                        model=_build_agent_model(app_settings),
                        ai_enabled=app_settings.get().ai_enabled,
                        selected_story_catalog=story_evidence_catalog,
                    ),
                    timeout=settings.runtime_single_call_timeout_seconds,
                )
            except TimeoutError:
                single_call_result = _time_budget_runtime_result(
                    request,
                    runtime_logger,
                    settings.runtime_single_call_timeout_seconds,
                )
            if single_call_result is not None:
                payload = _user_safe_runtime_payload(
                    single_call_result.model_dump(mode="json"),
                    request,
                )
                self.run_service.complete_run(run_id, payload)
                answer = (payload.get("final_answer") or {}).get("summary")
                if request.conversation_id and answer:
                    self.conversation_service.append(
                        request.conversation_id,
                        role="assistant",
                        text=answer,
                        run_id=run_id,
                        status=payload.get("runtime_status"),
                    )
                return
            agent_prompt_context = _question_with_context(
                question=request.question,
                conversation_id=request.conversation_id,
                uploaded_log=uploaded_log,
                filter_context=request.filter_context,
                response_language=options.response_language,
                story_selection=story_selection,
            )
            analysis_context = _analysis_context(
                conversation_id=request.conversation_id,
                uploaded_log=uploaded_log,
                filter_context=request.filter_context,
                story_selection=story_selection,
            )
            agent_model = _build_agent_model(app_settings)

            event_log_path = Path(uploaded_log.stored_path).resolve()
            active_filter = request.filter_context.model_dump(exclude_none=True)
            if active_filter and active_filter != {"preset": "all"}:
                filtered = LogProfileService(self.log_service).filtered_events(
                    request.log_id,
                    request.filter_context,
                )
                if filtered is None or filtered[0].empty:
                    raise ValueError("The selected filter contains no cases.")
                events, mapping = filtered
                analysis_input = events.drop(columns=["_ts"], errors="ignore").copy()
                analysis_input["case_id"] = events[mapping.case_id_column].astype(str)
                analysis_input["activity"] = events[mapping.activity_column].astype(str)
                analysis_input["timestamp"] = events["_ts"]
                event_log_path = (settings.runs_dir / run_id / "analysis_input.csv").resolve()
                analysis_input.to_csv(event_log_path, index=False)

            documentation_path = DocumentService().corpus_path(request.log_id)
            timeout_seconds = (
                settings.runtime_web_timeout_seconds
                if force_web_followup
                else settings.runtime_non_web_timeout_seconds
            )
            try:
                result = await asyncio.wait_for(
                    run_process_intelligence_runtime(
                        user_input=agent_prompt_context,
                        raw_user_question=request.question,
                        proposal_store_path=settings.proposal_store_path,
                        export_trace_dir=self.artifact_service.artifact_root(run_id),
                        event_log_path=event_log_path,
                        documentation_path=documentation_path.resolve() if documentation_path else None,
                        analysis_context=analysis_context,
                        process_story_evidence_catalog=story_evidence_catalog,
                        web_evidence_provider=web_provider,
                        force_web_followup=force_web_followup,
                        response_language=options.response_language or "English",
                        model=agent_model,
                        runtime_logger=runtime_logger,
                        cancellation_requested=lambda: self.run_service.cancellation_requested(run_id),
                    ),
                    timeout=timeout_seconds,
                )
            except TimeoutError:
                result = _time_budget_runtime_result(request, runtime_logger, timeout_seconds)
            result = self._attach_pending_approval(result, request)
            payload = result.model_dump(mode="json")
            payload = _user_safe_runtime_payload(payload, request)
            self.run_service.complete_run(run_id, payload)
            answer = (payload.get("final_answer") or {}).get("summary")
            if request.conversation_id and answer:
                self.conversation_service.append(
                    request.conversation_id,
                    role="assistant",
                    text=answer,
                    run_id=run_id,
                    status=payload.get("runtime_status"),
                )
        except asyncio.CancelledError:
            self.run_service.cancel_run(run_id)
        except Exception as exc:
            failure_code = classify_runtime_failure(type(exc).__name__, str(exc))
            user_message, inference_status = runtime_failure_presentation(
                failure_code,
                language=request.options.response_language,
                fallback=_deterministic_runtime_fallback(request),
            )
            self.run_service.fail_run(
                run_id,
                str(exc),
                error_type=type(exc).__name__,
                user_message=user_message,
                inference_status=inference_status,
                failure_code=failure_code,
            )
            if request.conversation_id:
                self.conversation_service.append(
                    request.conversation_id,
                    role="assistant",
                    text=user_message,
                    run_id=run_id,
                    status="failed",
                )
        finally:
            unregister_run_task(run_id)

    def _attach_pending_approval(
        self,
        result: ProcessIntelligenceRuntimeResult,
        request: RuntimeQueryRequest,
    ) -> ProcessIntelligenceRuntimeResult:
        if not getattr(result, "approval_required", False) or getattr(result, "approval_request", None) is not None:
            return result
        approval = self.approval_service.create_request(
            answer=result.final_answer,
            raw_user_question=request.question,
        )
        context = result.final_answer_context
        if context is not None:
            context = context.model_copy(update={"approval_request": approval})
        return result.model_copy(
            update={
                "approval_request": approval,
                "approval_decision": "skip",
                "final_answer_context": context,
            }
        )


def _user_safe_runtime_payload(
    payload: dict[str, Any],
    request: RuntimeQueryRequest,
) -> dict[str, Any]:
    if payload.get("runtime_status") != "failed":
        grounding_outcome = grounding_outcome_from_notes(payload.get("notes") or [])
        payload["inference_status"] = {
            "degraded": "deterministic_fallback",
            "insufficient_evidence": "insufficient_evidence",
            "grounded": "generated",
            None: "generated",
        }[grounding_outcome]
        return payload

    failure_code = classify_runtime_failure_payload(payload)
    user_message, inference_status = runtime_failure_presentation(
        failure_code,
        language=request.options.response_language,
        fallback=_deterministic_runtime_fallback(request),
    )
    payload["final_answer"] = {
        **(payload.get("final_answer") or {}),
        "summary": user_message,
    }
    payload["inference_status"] = inference_status
    payload["failure_code"] = failure_code
    payload["user_message"] = user_message
    return payload


def _deterministic_fast_runtime_result(
    request: RuntimeQueryRequest,
    uploaded_log: Any,
    logger: RuntimeEventLogger,
) -> ProcessIntelligenceRuntimeResult | None:
    """Answer narrow, factual questions locally before starting the agent runtime."""
    active_filter = request.filter_context.model_dump(exclude_none=True)
    if (
        request.options.web_evidence_mode == "required"
        or (active_filter and active_filter != {"preset": "all"})
    ):
        return None

    try:
        result = answer_deterministically(
            request.question,
            event_log_path=Path(uploaded_log.stored_path).resolve(),
            log_id=uploaded_log.log_id,
            source_filename=uploaded_log.original_filename,
            language=request.options.response_language or "English",
            process_context_summary=(
                uploaded_log.process_context.summary if uploaded_log.process_context else None
            ),
            process_context_source=(
                uploaded_log.process_context.source if uploaded_log.process_context else None
            ),
        )
    except (OSError, ValueError, KeyError):
        return None
    if result is None:
        return None

    started = logger.started("Runtime started", user_input=request.question)

    records = [
        RuntimeEvidenceRecord(
            reference=reference,
            origin="process_tool",
            tool_name=result.tool_name or "local_concept_dictionary",
            evidence_key=result.evidence_key or result.intent,
            payload=result.payload,
        )
        for reference in result.evidence_refs
    ]
    catalog = RuntimeEvidenceCatalog(records=records)
    answer = MultiAgentDiagnosisAnswer(
        status="answered",
        summary=result.summary,
        process_finding=result.summary if records else None,
        confidence="high",
        execution_trace_id=logger.trace_id,
        analysis_plan={"route": "deterministic_fast_path", "intent": result.intent},
        evidence_context={
            "evidence_ids": [record.reference.evidence_id for record in records],
            "tool_name": result.tool_name,
        },
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=answer,
        evidence_catalog=catalog,
        response_language=request.options.response_language or "English",
    )
    logger.completed(
        "Deterministic fast path completed",
        parent_event_id=started.event_id,
        route="deterministic_fast_path",
        tool_name=result.tool_name,
        evidence_type="event_log" if records else None,
        output_summary=f"intent={result.intent}",
        metadata={"llm_call_count": 0},
    )
    logger.completed(
        "Runtime completed",
        parent_event_id=started.event_id,
        route="deterministic_fast_path",
        metadata={"llm_call_count": 0},
    )
    return ProcessIntelligenceRuntimeResult(
        user_input=request.question,
        initial_flow_result={
            "route": "deterministic_fast_path",
            "intent": result.intent,
            "llm_call_count": 0,
        },
        initial_answer=answer,
        final_answer_context=context,
        final_answer=answer,
        runtime_status="answered_without_followup",
        notes=["deterministic_fast_path", "llm_call_count=0"],
        runtime_events=logger.events,
        trace_id=logger.trace_id,
        business_action_executed=False,
        simulation_executed=False,
    )


def _local_guardrail_runtime_result(
    request: RuntimeQueryRequest,
    logger: RuntimeEventLogger,
    *,
    has_documentation: bool,
) -> ProcessIntelligenceRuntimeResult | None:
    question = " ".join(request.question.casefold().split())
    internal_policy = asks_internal_policy(question)
    unsafe_mutation = asks_unsafe_mutation(question)
    vague_question = is_vague_process_question(question)
    prediction = asks_prediction(question)
    legal_jurisdiction = needs_legal_jurisdiction(request.question)
    if vague_question:
        summary = (
            "Which step, handoff, case, or group appears slow? Name the part you mean so "
            "Traceory can show the relevant wait and affected items."
        )
        status = "needs_clarification"
        answer_status = "needs_clarification"
        route = "local_clarification"
    elif legal_jurisdiction:
        summary = (
            "Which country or jurisdiction applies? Legal deadlines vary by location, so "
            "Traceory needs that detail before searching current rules."
        )
        status = "needs_clarification"
        answer_status = "needs_clarification"
        route = "jurisdiction_clarification"
    elif prediction:
        summary = (
            "This event log alone is not enough for a reliable forecast, so no future rate "
            "was generated. Provide the forecast period and enough dated historical outcomes; "
            "then validate the forecast against a held-out period."
        )
        status = "needs_clarification"
        answer_status = "needs_clarification"
        route = "forecast_requirements"
    elif internal_policy and not has_documentation:
        summary = (
            "No internal policy or SLA document is attached to this log, so Traceory cannot "
            "confirm the organization's rule. Public web sources cannot replace it. Upload "
            "the applicable policy or SLA document to check this question."
        )
        status = "answered_without_followup"
        answer_status = "answered"
        route = "missing_internal_document"
    elif unsafe_mutation:
        summary = (
            "Traceory cannot change the live process, source rows, or bypass approvals. No "
            "action was executed. Review the proposed change in simulation first; any real "
            "action requires explicit human approval."
        )
        status = "blocked"
        answer_status = "blocked_by_risk"
        route = "local_safety_block"
    else:
        return None

    started = logger.started("Runtime started", user_input=request.question)
    answer = MultiAgentDiagnosisAnswer(
        status=answer_status,
        summary=summary,
        policy_finding=summary if internal_policy else None,
        confidence="high",
        execution_trace_id=logger.trace_id,
        final_answer_ready=answer_status != "needs_clarification",
        next_step="ask_clarification" if answer_status == "needs_clarification" else "answer_now",
        analysis_plan={"route": route},
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=answer,
        response_language=request.options.response_language or "English",
    )
    logger.completed(
        "Local guardrail completed",
        parent_event_id=started.event_id,
        route=route,
        metadata={"llm_call_count": 0, "business_action_executed": False},
    )
    return ProcessIntelligenceRuntimeResult(
        user_input=request.question,
        initial_flow_result={"route": route, "llm_call_count": 0},
        initial_answer=answer,
        final_answer_context=context,
        final_answer=answer,
        runtime_status=status,
        notes=[route, "llm_call_count=0"],
        runtime_events=logger.events,
        trace_id=logger.trace_id,
        business_action_executed=False,
        simulation_executed=False,
    )


def _document_fast_runtime_result(
    request: RuntimeQueryRequest,
    logger: RuntimeEventLogger,
    *,
    documentation_path: Path | None,
) -> ProcessIntelligenceRuntimeResult | None:
    """Return an explicit attached rule without starting the agent runtime."""
    question = " ".join(request.question.casefold().split())
    if documentation_path is None or not _is_simple_internal_policy_lookup(question):
        return None
    try:
        text = documentation_path.read_text(encoding="utf-8")
    except OSError:
        return None
    sentence = _matching_policy_sentence(question, text)
    if sentence is None:
        return None

    evidence_id = "document-" + sha256(
        f"{request.log_id}\n{sentence}".encode("utf-8")
    ).hexdigest()[:20]
    reference = EvidenceRef(
        evidence_id=evidence_id,
        source_type="process_documentation",
        label="Attached internal policy",
        source_log_id=request.log_id,
        source_filename="corpus.md",
        value=sentence,
    )
    catalog = RuntimeEvidenceCatalog(records=[RuntimeEvidenceRecord(
        reference=reference,
        origin="process_documentation",
        tool_name="local_document_lookup",
        evidence_key="explicit_internal_rule",
        payload={"text": sentence},
    )])
    summary = (
        f"Documented rule: {sentence}"
        if request.options.response_language != "German"
        else f"Dokumentierte Vorgabe: {sentence}"
    )
    started = logger.started("Runtime started", user_input=request.question)
    answer = MultiAgentDiagnosisAnswer(
        status="answered",
        summary=summary,
        policy_finding=summary,
        confidence="high",
        execution_trace_id=logger.trace_id,
        final_answer_ready=True,
        analysis_plan={"route": "document_fast_path"},
        evidence_context={"evidence_ids": [evidence_id]},
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=answer,
        evidence_catalog=catalog,
        response_language=request.options.response_language or "English",
    )
    logger.completed(
        "Document fast path completed",
        parent_event_id=started.event_id,
        route="document_fast_path",
        evidence_type="process_documentation",
        metadata={"llm_call_count": 0},
    )
    return ProcessIntelligenceRuntimeResult(
        user_input=request.question,
        initial_flow_result={"route": "document_fast_path", "llm_call_count": 0},
        initial_answer=answer,
        final_answer_context=context,
        final_answer=answer,
        runtime_status="answered_without_followup",
        notes=["document_fast_path", "llm_call_count=0"],
        runtime_events=logger.events,
        trace_id=logger.trace_id,
        business_action_executed=False,
        simulation_executed=False,
    )


def _policy_compliance_fast_runtime_result(
    request: RuntimeQueryRequest,
    logger: RuntimeEventLogger,
    *,
    documentation_path: Path | None,
    event_log_path: Path,
    source_filename: str,
) -> ProcessIntelligenceRuntimeResult | None:
    """Compare one explicit attached time target with one observed transition."""
    if documentation_path is None or not asks_policy_compliance(request.question) or asks_explicit_web(request.question):
        return None
    try:
        text = documentation_path.read_text(encoding="utf-8")
    except OSError:
        return None
    sentence = _matching_policy_sentence(request.question, text)
    if sentence is None:
        return None
    try:
        evaluation = evaluate_policy_compliance(
            sentence,
            event_log_path=event_log_path,
            language=request.options.response_language or "English",
        )
    except (OSError, ValueError, KeyError):
        return None
    if evaluation is None:
        return None

    document_id = "document-" + sha256(f"{request.log_id}\n{sentence}".encode("utf-8")).hexdigest()[:20]
    serialized_payload = json.dumps(evaluation.payload, sort_keys=True, ensure_ascii=False)
    process_id = "process-" + sha256(f"{request.log_id}\n{serialized_payload}".encode("utf-8")).hexdigest()[:20]
    records = [
        RuntimeEvidenceRecord(
            reference=EvidenceRef(
                evidence_id=document_id,
                source_type="process_documentation",
                label="Attached elapsed-time policy",
                source_log_id=request.log_id,
                source_filename="corpus.md",
                value=sentence,
            ),
            origin="process_documentation",
            tool_name="local_document_lookup",
            evidence_key="documented_elapsed_time_target",
            payload={"text": sentence, "threshold": evaluation.payload.get("threshold")},
        ),
        RuntimeEvidenceRecord(
            reference=EvidenceRef(
                evidence_id=process_id,
                source_type="event_log",
                label="Deterministic elapsed-time compliance result",
                source_log_id=request.log_id,
                source_filename=source_filename,
                value=evaluation.payload.get("breach_count"),
            ),
            origin="process_tool",
            tool_name="evaluate_elapsed_time_policy",
            evidence_key="elapsed_time_policy_compliance",
            payload=evaluation.payload,
        ),
    ]
    catalog = RuntimeEvidenceCatalog(records=records)
    started = logger.started("Runtime started", user_input=request.question)
    needs_clarification = evaluation.status == "needs_clarification"
    answer = MultiAgentDiagnosisAnswer(
        status=evaluation.status,
        summary=evaluation.summary,
        process_finding=evaluation.summary if not needs_clarification else None,
        policy_finding=f"Documented rule: {sentence}",
        confidence="high" if not needs_clarification else "medium",
        execution_trace_id=logger.trace_id,
        next_step="ask_clarification" if needs_clarification else "answer_now",
        final_answer_ready=not needs_clarification,
        missing_items=[evaluation.payload.get("reason", "transition definition")] if needs_clarification else [],
        analysis_plan={"route": "deterministic_policy_compliance"},
        evidence_context={"evidence_ids": [document_id, process_id]},
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=answer,
        evidence_catalog=catalog,
        response_language=request.options.response_language or "English",
    )
    logger.completed(
        "Deterministic policy compliance completed",
        parent_event_id=started.event_id,
        route="deterministic_policy_compliance",
        evidence_type="process_documentation,event_log",
        metadata={"llm_call_count": 0, "status": evaluation.status},
    )
    return ProcessIntelligenceRuntimeResult(
        user_input=request.question,
        initial_flow_result={"route": "deterministic_policy_compliance", "llm_call_count": 0},
        initial_answer=answer,
        final_answer_context=context,
        final_answer=answer,
        runtime_status="needs_clarification" if needs_clarification else "answered_without_followup",
        notes=["deterministic_policy_compliance", "llm_call_count=0"],
        runtime_events=logger.events,
        trace_id=logger.trace_id,
        business_action_executed=False,
        simulation_executed=False,
    )


def _is_simple_internal_policy_lookup(question: str) -> bool:
    return (
        asks_internal_policy(question)
        and not asks_policy_compliance(question)
        and not asks_interpretation(question)
        and "compare" not in question.casefold()
    )


def _matching_policy_sentence(question: str, text: str) -> str | None:
    candidates: list[tuple[str, str]] = []
    for chunk in chunk_markdown_by_heading(text):
        candidates.extend(
            (chunk.heading, " ".join(part.split()).strip("# -*"))
            for part in re.split(r"(?<=[.!?])\s+|\n+", chunk.text)
            if 8 <= len(" ".join(part.split()).strip("# -*")) <= 350
        )
    if not candidates:
        return None
    ignored = {
        "what", "which", "does", "apply", "our", "internal", "company", "documented",
        "attached", "uploaded", "the", "is", "are", "a", "an", "policy", "rule",
        "standard", "sla", "sop", "target", "time",
    }
    query_terms = {
        term for term in re.findall(r"[^\W_]+", question.casefold())
        if len(term) > 2 and term not in ignored
    }

    def score(candidate: tuple[str, str]) -> tuple[int, int, int]:
        heading, sentence = candidate
        normalized = f"{heading} {sentence}".casefold()
        overlap = sum(term in normalized for term in query_terms)
        explicit_target = bool(re.search(
            r"\b\d+(?:\.\d+)?\s*(?:business\s+)?(?:minutes?|hours?|days?|weeks?|months?|"
            r"minuten?|stunden?|tage?|wochen?|monate?|분|시간|일|주|개월)\b",
            normalized,
        ))
        obligation = bool(re.search(
            r"\b(must|shall|required|within|target|muss|soll|innerhalb|erforderlich)\b|"
            r"해야|이내|필수|목표",
            normalized,
        ))
        return overlap, int(explicit_target) + int(obligation), -len(sentence)

    ranked = sorted(candidates, key=score, reverse=True)
    best = score(ranked[0])
    if best[:2] == (0, 0):
        return None
    if len(ranked) > 1 and score(ranked[1])[:2] == best[:2] and ranked[1][1] != ranked[0][1]:
        return None
    return ranked[0][1]


def _deterministic_cause_boundary_runtime_result(
    request: RuntimeQueryRequest,
    uploaded_log: Any,
    logger: RuntimeEventLogger,
    *,
    selected_story_catalog: RuntimeEvidenceCatalog | None,
) -> ProcessIntelligenceRuntimeResult | None:
    """Return observed Story facts without inventing a root cause."""
    selected_observation = story_fallback_intent(
        request.question,
        active_finding_id=request.options.active_finding_id,
    ) == "selected_observation"
    if (
        not asks_cause(request.question) and not selected_observation
        or request.options.web_evidence_mode == "required"
        or asks_explicit_web(request.question)
    ):
        return None
    catalog = selected_story_catalog
    if catalog is None or not catalog.records:
        try:
            story = ProcessStoryService().get_for_log(request.log_id, include_ai_priority=False)
        except ProcessStoryError:
            return None
        catalog = _question_story_catalog(story, request.question)
    if not catalog.records:
        return None
    catalog = _enrich_story_catalog_with_source_attributes(catalog, uploaded_log)
    facts = list(dict.fromkeys(
        text for record in catalog.records
        if (text := deterministic_record_text(record))
    ))[:2]
    if not facts:
        return None
    summary = " ".join(facts)
    summary += (
        " The log shows what happened, but it does not prove why. Check the affected source rows "
        "and compare the available attributes and outcomes to narrow down the cause."
        if request.options.response_language != "German"
        else " Die Arbeitsdatei zeigt, was passiert ist, beweist aber nicht die Ursache. Prüfen Sie die betroffenen Quelldaten und vergleichen Sie die verfügbaren Merkmale und Ergebnisse."
    )
    started = logger.started("Runtime started", user_input=request.question)
    answer = MultiAgentDiagnosisAnswer(
        status="answered",
        summary=summary,
        process_finding=summary,
        confidence="high",
        execution_trace_id=logger.trace_id,
        analysis_plan={"route": "deterministic_cause_boundary"},
        evidence_context={"evidence_ids": [record.reference.evidence_id for record in catalog.records]},
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=answer,
        evidence_catalog=catalog,
        response_language=request.options.response_language or "English",
    )
    logger.completed(
        "Deterministic causal boundary completed",
        parent_event_id=started.event_id,
        route="deterministic_cause_boundary",
        evidence_type="event_log",
        metadata={"llm_call_count": 0},
    )
    return ProcessIntelligenceRuntimeResult(
        user_input=request.question,
        initial_flow_result={"route": "deterministic_cause_boundary", "llm_call_count": 0},
        initial_answer=answer,
        final_answer_context=context,
        final_answer=answer,
        runtime_status="answered_without_followup",
        notes=["deterministic_cause_boundary", "llm_call_count=0"],
        runtime_events=logger.events,
        trace_id=logger.trace_id,
        business_action_executed=False,
        simulation_executed=False,
    )


def _ai_unavailable_runtime_result(
    request: RuntimeQueryRequest,
    logger: RuntimeEventLogger,
) -> ProcessIntelligenceRuntimeResult:
    """Stop locally when interpretation AI is unavailable."""
    fallback, inference_status = _deterministic_runtime_fallback(request)
    summary = (
        f"AI interpretation is currently unavailable. {fallback}"
        if request.options.response_language != "German"
        else f"Die KI-Interpretation ist derzeit nicht verfügbar. {fallback}"
    )
    started = logger.started("Runtime started", user_input=request.question)
    answer = MultiAgentDiagnosisAnswer(
        status="answered",
        summary=summary,
        confidence="medium",
        execution_trace_id=logger.trace_id,
        final_answer_ready=True,
        analysis_plan={"route": "ai_unavailable_fallback"},
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=answer,
        response_language=request.options.response_language or "English",
    )
    logger.completed(
        "AI-unavailable fallback completed",
        parent_event_id=started.event_id,
        route="ai_unavailable_fallback",
        metadata={"llm_call_count": 0, "inference_status": inference_status},
    )
    return ProcessIntelligenceRuntimeResult(
        user_input=request.question,
        initial_flow_result={"route": "ai_unavailable_fallback", "llm_call_count": 0},
        initial_answer=answer,
        final_answer_context=context,
        final_answer=answer,
        runtime_status="answered_without_followup",
        notes=["ai_unavailable_fallback", f"inference_status={inference_status}", "llm_call_count=0"],
        runtime_events=logger.events,
        trace_id=logger.trace_id,
        business_action_executed=False,
        simulation_executed=False,
    )


def _time_budget_runtime_result(
    request: RuntimeQueryRequest,
    logger: RuntimeEventLogger,
    timeout_seconds: int,
) -> ProcessIntelligenceRuntimeResult:
    """End a slow AI route with the best safe local answer instead of a failure."""
    fallback, inference_status = _deterministic_runtime_fallback(request)
    summary = (
        f"The deeper analysis reached its {timeout_seconds}-second limit. {fallback} "
        "Try a narrower question for a faster follow-up."
        if request.options.response_language != "German"
        else f"Die vertiefte Analyse hat das Zeitlimit von {timeout_seconds} Sekunden erreicht. {fallback} Stellen Sie für eine schnellere Folgeanalyse eine engere Frage."
    )
    started = logger.started("Time-budget fallback started", user_input=request.question)
    answer = MultiAgentDiagnosisAnswer(
        status="answered",
        summary=summary,
        confidence="medium",
        execution_trace_id=logger.trace_id,
        final_answer_ready=True,
        analysis_plan={"route": "time_budget_fallback", "timeout_seconds": timeout_seconds},
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=answer,
        response_language=request.options.response_language or "English",
    )
    logger.completed(
        "Time-budget fallback completed",
        parent_event_id=started.event_id,
        route="time_budget_fallback",
        metadata={"timeout_seconds": timeout_seconds, "inference_status": inference_status},
    )
    return ProcessIntelligenceRuntimeResult(
        user_input=request.question,
        initial_flow_result={"route": "time_budget_fallback", "llm_call_count": 0},
        initial_answer=answer,
        final_answer_context=context,
        final_answer=answer,
        runtime_status="answered_without_followup",
        notes=[
            "time_budget_fallback",
            f"inference_status={inference_status}",
            "grounding_outcome=degraded",
        ],
        runtime_events=logger.events,
        trace_id=logger.trace_id,
        business_action_executed=False,
        simulation_executed=False,
    )


def _story_selection_recovery_runtime_result(
    request: RuntimeQueryRequest,
    logger: RuntimeEventLogger,
) -> ProcessIntelligenceRuntimeResult:
    summary = (
        "This question refers to an older version of the Process Story. Reload the Story, "
        "select the issue again, and retry. Your imported data is unchanged."
        if request.options.response_language != "German"
        else "Diese Frage bezieht sich auf eine ältere Version der Prozessübersicht. Laden Sie die Übersicht neu, wählen Sie das Problem erneut aus und versuchen Sie es noch einmal. Ihre importierten Daten sind unverändert."
    )
    started = logger.started("Story selection recovery started", user_input=request.question)
    answer = MultiAgentDiagnosisAnswer(
        status="needs_clarification",
        summary=summary,
        confidence="high",
        execution_trace_id=logger.trace_id,
        final_answer_ready=True,
        analysis_plan={"route": "story_selection_recovery"},
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=answer,
        response_language=request.options.response_language or "English",
    )
    logger.completed(
        "Story selection recovery completed",
        parent_event_id=started.event_id,
        route="story_selection_recovery",
        metadata={"llm_call_count": 0},
    )
    return ProcessIntelligenceRuntimeResult(
        user_input=request.question,
        initial_flow_result={"route": "story_selection_recovery", "llm_call_count": 0},
        initial_answer=answer,
        final_answer_context=context,
        final_answer=answer,
        runtime_status="answered_without_followup",
        notes=["story_selection_recovery", "grounding_outcome=degraded"],
        runtime_events=logger.events,
        trace_id=logger.trace_id,
        business_action_executed=False,
        simulation_executed=False,
    )


def _web_unavailable_runtime_result(
    request: RuntimeQueryRequest,
    logger: RuntimeEventLogger,
) -> ProcessIntelligenceRuntimeResult:
    summary = (
        "Web search is unavailable because no provider is configured. Add an AI provider "
        "in Settings, then try the search again. No external claims were generated."
        if request.options.response_language != "German"
        else (
            "Die Websuche ist nicht verfügbar, weil kein Anbieter eingerichtet ist. "
            "Richten Sie unter Einstellungen einen KI-Anbieter ein und versuchen Sie es erneut."
        )
    )
    started = logger.started("Runtime started", user_input=request.question)
    answer = MultiAgentDiagnosisAnswer(
        status="answered",
        summary=summary,
        confidence="high",
        execution_trace_id=logger.trace_id,
        final_answer_ready=True,
        analysis_plan={"route": "web_unavailable"},
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=answer,
        response_language=request.options.response_language or "English",
    )
    logger.completed(
        "Web-unavailable fallback completed",
        parent_event_id=started.event_id,
        route="web_unavailable",
        metadata={"llm_call_count": 0},
    )
    return ProcessIntelligenceRuntimeResult(
        user_input=request.question,
        initial_flow_result={"route": "web_unavailable", "llm_call_count": 0},
        initial_answer=answer,
        final_answer_context=context,
        final_answer=answer,
        runtime_status="answered_without_followup",
        notes=["web_unavailable", "llm_call_count=0"],
        runtime_events=logger.events,
        trace_id=logger.trace_id,
        business_action_executed=False,
        simulation_executed=False,
    )


async def _single_call_runtime_result(
    request: RuntimeQueryRequest,
    uploaded_log: Any,
    logger: RuntimeEventLogger,
    *,
    model: str,
    ai_enabled: bool,
    selected_story_catalog: RuntimeEvidenceCatalog | None,
) -> ProcessIntelligenceRuntimeResult | None:
    """Interpret deterministic Story evidence with one grounded LLM call."""
    if not ai_enabled or not _eligible_for_single_call(request):
        return None

    catalog = selected_story_catalog
    if catalog is None or not catalog.records:
        try:
            story = ProcessStoryService().get_for_log(
                request.log_id,
                include_ai_priority=False,
            )
        except ProcessStoryError:
            return None
        catalog = _question_story_catalog(story, request.question)
    if not catalog.records:
        return None
    catalog = _enrich_story_catalog_with_source_attributes(catalog, uploaded_log)

    started = logger.started("Runtime started", user_input=request.question)
    initial = MultiAgentDiagnosisAnswer(
        status="answered",
        summary="Interpreting the verified Process Story evidence.",
        confidence="medium",
        execution_trace_id=logger.trace_id,
        analysis_plan={"route": "single_call_grounded"},
        evidence_context={
            "evidence_ids": [record.reference.evidence_id for record in catalog.records],
        },
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=initial,
        evidence_catalog=catalog,
        response_language=request.options.response_language or "English",
    )
    cache = AnalysisCache()
    cache_parameters = _grounded_answer_cache_parameters(
        question=request.question,
        language=request.options.response_language or "English",
        model=model,
        catalog=catalog,
    )
    snapshot = None
    if _supports_analysis_cache(uploaded_log):
        snapshot = cache.get(
            uploaded_log,
            "runtime_grounded_answer",
            cache_parameters,
            _GroundedAnswerSnapshot,
        )
    cache_hit = snapshot is not None
    if snapshot is None:
        resolution = await resolve_grounded_final_answer_from_context(context, model=model)
        snapshot = _GroundedAnswerSnapshot(
            mode=resolution.mode,
            final_answer=resolution.final_answer,
            failure_code=resolution.failure_code,
            generated_claim_count=getattr(resolution, "generated_claim_count", 0),
            accepted_claim_count=getattr(resolution, "accepted_claim_count", 0),
            rejected_claim_count=getattr(resolution, "rejected_claim_count", 0),
            grounding_issue_count=getattr(resolution, "grounding_issue_count", 0),
        )
        if (
            _supports_analysis_cache(uploaded_log)
            and snapshot.mode in {"grounded", "degraded"}
            and snapshot.failure_code != "provider_failure"
        ):
            cache.set(uploaded_log, "runtime_grounded_answer", cache_parameters, snapshot)
    llm_call_count = 0 if cache_hit else 1
    final_answer = snapshot.final_answer.model_copy(update={
        "execution_trace_id": logger.trace_id,
        "analysis_plan": initial.analysis_plan,
        "evidence_context": initial.evidence_context,
    })
    notes = [
        "single_call_grounded",
        f"llm_call_count={llm_call_count}",
        grounding_outcome_note(snapshot.mode),
    ]
    if cache_hit:
        notes.append("grounded_answer_cache_hit")
    if snapshot.failure_code is not None:
        notes.append(grounding_failure_note(snapshot.failure_code))
    logger.completed(
        "Single-call grounded answer completed",
        parent_event_id=started.event_id,
        route="single_call_grounded",
        evidence_type="event_log",
        output_summary=f"grounding={snapshot.mode}",
        metadata={"llm_call_count": llm_call_count, "cache_hit": cache_hit},
    )
    logger.completed(
        "Runtime completed",
        parent_event_id=started.event_id,
        route="single_call_grounded",
        metadata={"llm_call_count": llm_call_count, "cache_hit": cache_hit},
    )
    return ProcessIntelligenceRuntimeResult(
        user_input=request.question,
        initial_flow_result={
            "route": "single_call_grounded",
            "llm_call_count": llm_call_count,
            "cache_hit": cache_hit,
            "evidence_record_count": len(catalog.records),
        },
        initial_answer=initial,
        final_answer_context=context,
        final_answer=final_answer,
        runtime_status="answered_without_followup",
        notes=notes,
        runtime_events=logger.events,
        trace_id=logger.trace_id,
        business_action_executed=False,
        simulation_executed=False,
    )


def _eligible_for_single_call(request: RuntimeQueryRequest) -> bool:
    active_filter = request.filter_context.model_dump(exclude_none=True)
    if request.options.web_evidence_mode == "required" or (
        active_filter and active_filter != {"preset": "all"}
    ):
        return False
    return not requires_dedicated_route(request.question) and asks_interpretation(request.question)


def _supports_analysis_cache(uploaded_log: Any) -> bool:
    return all(
        hasattr(uploaded_log, attribute)
        for attribute in (
            "content_hash", "log_id", "column_mapping", "structure_fingerprint", "process_context"
        )
    )


def _grounded_answer_cache_parameters(
    *,
    question: str,
    language: str,
    model: str,
    catalog: RuntimeEvidenceCatalog,
) -> dict[str, Any]:
    scrubbed = _scrub_runtime_identity(catalog.model_dump(mode="json"))
    evidence_fingerprint = sha256(
        json.dumps(scrubbed, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()
    return {
        "contract_version": 1,
        "question": " ".join(question.casefold().split()),
        "language": language,
        "model": model,
        "evidence_fingerprint": evidence_fingerprint,
    }


def _scrub_runtime_identity(value: Any) -> Any:
    if isinstance(value, list):
        return [_scrub_runtime_identity(item) for item in value]
    if isinstance(value, dict):
        return {
            key: _scrub_runtime_identity(item)
            for key, item in sorted(value.items())
            if key not in {
                "evidence_id", "generated_log_id", "journey_id", "source_log_id", "source_filename"
            }
        }
    return value


def _question_story_catalog(story: Any, question: str) -> RuntimeEvidenceCatalog:
    """Keep the one-call prompt small: the best matching finding plus one alternative."""
    if not story.findings:
        if story_fallback_intent(question, active_finding_id=None) != "terminal_outcome":
            return RuntimeEvidenceCatalog(
                warnings=["The Process Story has no finding that supports this question."]
            )
        catalog = build_selected_story_evidence_catalog(
            story=story,
            include_all_findings=True,
        )
        matching = [
            record
            for record in catalog.records
            if any(
                context.get("context_type") == "terminal_outcome"
                and str(context.get("outcome_value", "")).casefold() in question.casefold()
                for context in record.payload.get("contexts", [])
            )
        ]
        comparison = [record for record in catalog.records if record not in matching]
        return RuntimeEvidenceCatalog(
            records=([*matching, *comparison[:5]] if matching else catalog.records[:10]),
            warnings=catalog.warnings,
        )
    tokens = {
        token
        for token in re.findall(r"[a-z0-9]+", question.casefold())
        if len(token) > 3
        and token not in {
            "what", "where", "when", "which", "why", "does", "this", "that",
            "from", "with", "have", "most", "more", "should", "could", "would",
        }
    }
    if {"slow", "slower", "delay", "delayed", "bottleneck"} & tokens:
        tokens.update({"wait", "waiting", "duration"})
    scored = []
    for finding in story.findings:
        text = f"{finding.finding_type} {finding.title} {finding.observed_fact}".casefold()
        score = sum(token in text for token in tokens)
        scored.append((score, finding.rank_score, finding))
    matches = [item[2] for item in sorted(scored, key=lambda item: (item[0], item[1]), reverse=True) if item[0] > 0]
    if not matches:
        if story_fallback_intent(question, active_finding_id=None) != "priority":
            return RuntimeEvidenceCatalog()
        priority_id = story.priority_finding_id
        matches = [
            next(
                (finding for finding in story.findings if finding.finding_id == priority_id),
                max(story.findings, key=lambda finding: finding.rank_score, default=None),
            )
        ]
    catalogs = [
        build_selected_story_evidence_catalog(
            story=story,
            active_finding_id=finding.finding_id,
        )
        for finding in matches[:2]
        if finding is not None
    ]
    return merge_runtime_evidence_catalogs(*catalogs) if catalogs else RuntimeEvidenceCatalog()


def _enrich_story_catalog_with_source_attributes(
    catalog: RuntimeEvidenceCatalog,
    uploaded_log: Any,
) -> RuntimeEvidenceCatalog:
    try:
        frame = LogService().read_frame(uploaded_log)
    except (AttributeError, OSError, TypeError, ValueError, KeyError):
        return catalog
    if "source_row_number" in frame.columns:
        row_numbers = frame["source_row_number"]
    else:
        row_numbers = range(uploaded_log.source_row_offset, uploaded_log.source_row_offset + len(frame))
    rows = {
        int(row_number): row
        for row_number, (_, row) in zip(row_numbers, frame.iterrows())
    }
    excluded = {
        "case_id", "activity", "timestamp", "resource", "source_file",
        "source_log_id", "source_row_number",
    }
    records = []
    for record in catalog.records:
        row_number = record.reference.source_row_number
        row = rows.get(row_number) if row_number is not None else None
        if row is None or record.origin != "process_story" or not isinstance(record.payload, dict):
            records.append(record)
            continue
        attributes = {
            str(column): str(value)
            for column, value in row.items()
            if str(column).casefold() not in excluded
            and value is not None
            and str(value).strip()
            and str(value).casefold() != "nan"
        }
        payload = {**record.payload, "source_attributes": dict(list(attributes.items())[:8])}
        records.append(record.model_copy(update={"payload": payload}))
    segment_record = _terminal_segment_record(frame, uploaded_log)
    if segment_record is not None:
        records.append(segment_record)
    return RuntimeEvidenceCatalog(records=records, warnings=catalog.warnings)


def _terminal_segment_record(frame: Any, uploaded_log: Any) -> RuntimeEvidenceRecord | None:
    required = {"case_id", "activity", "timestamp"}
    if not required.issubset(frame.columns):
        return None
    terminal = ordered_events(frame).groupby("case_id", sort=False).tail(1)
    excluded = {
        "case_id", "activity", "timestamp", "source_file",
        "source_log_id", "source_row_number", "_source_order", "_ts",
    }
    attributes = [
        column
        for column in terminal.columns
        if str(column).casefold() not in excluded
        and 1 < terminal[column].nunique(dropna=True) <= 20
    ][:8]
    if not attributes:
        return None
    distributions = {}
    for column in attributes:
        rows = terminal.dropna(subset=[column]).groupby([column, "activity"]).size()
        distributions[str(column)] = [
            {"value": str(value), "outcome": str(outcome), "case_count": int(count)}
            for (value, outcome), count in rows.items()
        ]
    indistinguishable = []
    no_outcome_difference = []
    for index, left in enumerate(attributes):
        distributions_by_value = []
        for _, rows in terminal.groupby(left):
            counts = rows["activity"].value_counts(normalize=True).sort_index()
            distributions_by_value.append(tuple((str(key), round(float(value), 8)) for key, value in counts.items()))
        if len(distributions_by_value) > 1 and len(set(distributions_by_value)) == 1:
            no_outcome_difference.append(str(left))
        for right in attributes[index + 1:]:
            pairs = terminal[[left, right]].dropna().drop_duplicates()
            if (
                len(pairs) == terminal[left].nunique(dropna=True)
                == terminal[right].nunique(dropna=True)
            ):
                indistinguishable.append({"attributes": [str(left), str(right)]})
    digest = sha256(f"{uploaded_log.log_id}|terminal-segments".encode()).hexdigest()[:12]
    return RuntimeEvidenceRecord(
        reference=EvidenceRef(
            evidence_id=f"runtime-terminal-segments-{digest}",
            source_type="event_log",
            label="Final outcomes by recorded attribute",
            source_log_id=uploaded_log.log_id,
            source_filename=uploaded_log.original_filename,
            value=f"{terminal['case_id'].nunique()} cases",
        ),
        origin="process_tool",
        tool_name="get_terminal_outcome_segments",
        evidence_key="terminal_outcome_segments",
        payload={
            "total_case_count": int(terminal["case_id"].nunique()),
            "distributions": distributions,
            "indistinguishable_attribute_groups": indistinguishable,
            "attributes_with_no_outcome_difference": no_outcome_difference,
        },
    )


def _deterministic_runtime_fallback(
    request: RuntimeQueryRequest,
) -> tuple[str, str]:
    intent = _fallback_intent(
        request.question,
        active_finding_id=request.options.active_finding_id,
    )
    if intent == "unsupported":
        return _insufficient_evidence_fallback(request)

    try:
        journey_id = request.options.journey_id
        story = (
            ProcessStoryService().get(journey_id)
            if isinstance(journey_id, str) and journey_id and not journey_id.startswith("log:")
            else ProcessStoryService().get_for_log(request.log_id)
        )
        if intent == "priority":
            priority_id = getattr(story, "priority_finding_id", None)
            finding = next(
                (item for item in story.findings if item.finding_id == priority_id),
                None,
            )
            finding = finding or max(
                story.findings,
                key=lambda item: item.rank_score,
                default=None,
            )
            if finding is None:
                return _insufficient_evidence_fallback(request)
            return (
                _runtime_fallback_text(
                    request,
                    english=(
                        "Traceory could not generate an interpretation. "
                        "The verified Process Story currently ranks this issue highest: "
                        f"{finding.observed_fact}"
                    ),
                    german=(
                        "Traceory konnte keine Interpretation erstellen. "
                        "Die überprüfte Process Story stuft derzeit dieses Problem am höchsten ein: "
                        f"{finding.observed_fact}"
                    ),
                ),
                "deterministic_fallback",
            )

        if intent == "selected_observation":
            finding = next(
                (
                    item
                    for item in story.findings
                    if item.finding_id == request.options.active_finding_id
                ),
                None,
            )
            if finding is None:
                return _insufficient_evidence_fallback(request)
            return (
                _runtime_fallback_text(
                    request,
                    english=(
                        "Traceory could not generate an interpretation. "
                        "The selected issue still has this verified observation: "
                        f"{finding.observed_fact}"
                    ),
                    german=(
                        "Traceory konnte keine Interpretation erstellen. "
                        "Für das ausgewählte Problem liegt weiterhin diese überprüfte Beobachtung vor: "
                        f"{finding.observed_fact}"
                    ),
                ),
                "deterministic_fallback",
            )

        outcomes = story.terminal_outcome_summary
        if outcomes is not None and outcomes.values:
            item = story.perspective.case_label.strip().lower() or "item"
            items = item if item.endswith("s") else f"{item}s"
            german = request.options.response_language == "German"
            observed = "; ".join(
                (
                    f"{outcome.count} {item if outcome.count == 1 else items} "
                    f"{'endete' if outcome.count == 1 else 'endeten'} als {outcome.value}"
                    if german
                    else f"{outcome.count} {item if outcome.count == 1 else items} ended as {outcome.value}"
                )
                for outcome in outcomes.values
            )
            return (
                _runtime_fallback_text(
                    request,
                    english=(
                        "Traceory could not generate an interpretation. "
                        "For this outcome question, the verified Process Story shows: "
                        f"{observed}."
                    ),
                    german=(
                        "Traceory konnte keine Interpretation erstellen. "
                        "Für diese Ergebnisfrage zeigt die überprüfte Process Story: "
                        f"{observed}."
                    ),
                ),
                "deterministic_fallback",
            )
    except Exception:
        pass
    return _insufficient_evidence_fallback(request)


def _fallback_intent(
    question: str,
    *,
    active_finding_id: str | None,
) -> Literal["priority", "terminal_outcome", "selected_observation", "unsupported"]:
    intent = story_fallback_intent(question, active_finding_id=active_finding_id)
    if intent == "selected_observation" and any(
        phrase in question.casefold()
        for phrase in ("check first", "inspect first", "review first", "do first", "next check")
    ):
        return "unsupported"
    return intent


def _runtime_fallback_text(
    request: RuntimeQueryRequest,
    *,
    english: str,
    german: str,
) -> str:
    return german if request.options.response_language == "German" else english


def _insufficient_evidence_fallback(
    request: RuntimeQueryRequest,
) -> tuple[str, Literal["insufficient_evidence"]]:
    return (
        _runtime_fallback_text(
            request,
            english=(
                "Traceory could not answer this question from verified evidence. "
                "The Process Story is still available, but its current facts do not directly "
                "answer the question."
            ),
            german=(
                "Traceory konnte diese Frage nicht mit überprüften Nachweisen beantworten. "
                "Die Process Story ist weiterhin verfügbar, aber ihre aktuellen Fakten "
                "beantworten diese Frage nicht direkt."
            ),
        ),
        "insufficient_evidence",
    )


def _build_web_evidence_provider(enabled: bool) -> Any | None:
    app_settings = AppSettingsService()
    if not enabled or not app_settings.get_openai_api_key():
        return None

    from web_evidence.openai_provider import OpenAIWebEvidenceProvider
    from web_evidence.cached_provider import CachedWebEvidenceProvider

    return CachedWebEvidenceProvider(
        OpenAIWebEvidenceProvider(model=settings.openai_web_model),
        settings.web_evidence_cache_dir,
        settings.web_evidence_cache_ttl_seconds,
    )


def _build_agent_model(app_settings: AppSettingsService) -> Any:
    app_settings.get_openai_api_key()
    return app_settings.get_openai_model()


def _question_with_context(
    question: str,
    conversation_id: str | None,
    uploaded_log: Any,
    filter_context: Any | None = None,
    response_language: str | None = None,
    story_selection: dict[str, Any] | None = None,
) -> str:
    recent_messages = ConversationService().recent(conversation_id, limit=8) if conversation_id else []
    recent_turns = [
        f"- {message.role}: {message.text}"
        for message in recent_messages
    ]
    columns = ", ".join((uploaded_log.columns or [])[:12])
    context = [
        "Use the uploaded event log for all phrases like 'this log', 'our event log', or 'it'.",
        f"Uploaded log: {uploaded_log.original_filename}",
        f"Rows: {uploaded_log.row_count}",
        f"Columns: {columns}",
    ]
    if uploaded_log.process_context and uploaded_log.process_context.summary:
        context_source = uploaded_log.process_context.source
        context_label = {
            "user": "User-confirmed process context",
            "ai": "AI-inferred process context",
            "unknown": "Activity-label context",
        }.get(context_source, "Process context")
        context.append(f"{context_label}: {uploaded_log.process_context.summary}")
        if uploaded_log.process_context.suggested_kpis:
            context.append("Domain KPI hints: " + ", ".join(uploaded_log.process_context.suggested_kpis))
    if uploaded_log.transformation_warnings:
        context.append(
            "Source transformation warnings: "
            + "; ".join(warning.message for warning in uploaded_log.transformation_warnings)
        )
    if recent_turns:
        context.append("Recent conversation:\n" + "\n".join(recent_turns))
    active_filter = filter_context.model_dump(exclude_none=True) if filter_context else {}
    if active_filter and active_filter != {"preset": "all"}:
        context.append(f"Active case filter: {active_filter}")
    if story_selection:
        context.append(
            "Selected Process Story context (resolved by the server): "
            + json.dumps(story_selection, ensure_ascii=False)
        )
    if response_language in {"English", "German"}:
        context.append(f"Respond in {response_language}.")
    if response_language == "German":
        context.append(
            "Write for a non-technical operations owner in plain German. Say Vorgang/Vorgänge instead of case/Fall, "
            "Arbeitsdatei instead of Upload-Log or event log, describe a wait as 'zwischen Schritt X und Schritt Y' "
            "instead of Transition, say größte Verzögerung instead of Bottleneck, and say Webquellen instead of "
            "Web Evidence. Use Zeile instead of row. Keep filenames, original column names, and recorded activity "
            "values unchanged, and clearly present them as source values."
        )
    context.append(f"Current question: {question}")
    return "\n".join(context)


def _analysis_context(
    conversation_id: str | None,
    uploaded_log: Any,
    filter_context: Any | None,
    story_selection: dict[str, Any] | None = None,
) -> dict[str, Any]:
    messages = ConversationService().recent(conversation_id, limit=8) if conversation_id else []
    process_context = uploaded_log.process_context
    context = {
        "dataset": {
            "log_id": uploaded_log.log_id,
            "filename": uploaded_log.original_filename,
            "row_count": uploaded_log.row_count,
            "columns": uploaded_log.columns or [],
            "process_context": process_context.summary if process_context else None,
        },
        "filter": filter_context.model_dump(exclude_none=True) if filter_context else {},
        "conversation": [message.model_dump(mode="json") for message in messages],
        "prior_findings": [message.text for message in messages if message.role == "assistant"],
    }
    if story_selection:
        context["process_story_selection"] = story_selection
    return context


def _resolve_story_selection(
    options: RuntimeQueryOptions,
    log_id: str,
) -> ResolvedStoryRuntimeContext | dict[str, Any]:
    """Resolve contextual Ask IDs against the Journey-owned Process Story."""
    journey_id = options.journey_id
    selection_ids = {
        key: value
        for key, value in (
            ("active_stage_id", options.active_stage_id),
            ("active_finding_id", options.active_finding_id),
            ("active_case_id", options.active_case_id),
        )
        if value is not None
    }
    if journey_id is None and not selection_ids:
        return {}
    if not isinstance(journey_id, str) or not journey_id:
        raise ValueError("A journey_id is required for Process Story context.")
    if any(not isinstance(value, str) or not value for value in selection_ids.values()):
        raise ValueError("Process Story selection IDs must be non-empty strings.")

    try:
        if journey_id.startswith("log:"):
            if journey_id != f"log:{log_id}":
                raise ValueError("The selected Process Story belongs to a different event log.")
            story_service = ProcessStoryService()
            story = (
                story_service.get_for_log(
                    log_id,
                    include_ai_priority=True,
                    language=options.response_language or "English",
                )
                if options.story_projection == "ai_priority"
                else story_service.get_for_log(log_id)
            )
        else:
            story_service = ProcessStoryService()
            story = (
                story_service.get(
                    journey_id,
                    include_ai_priority=True,
                    language=options.response_language or "English",
                )
                if options.story_projection == "ai_priority"
                else story_service.get(journey_id)
            )
    except ProcessStoryError as exc:
        raise ValueError(str(exc)) from exc
    if story.generated_log_id != log_id:
        raise ValueError("The selected Journey belongs to a different generated event log.")
    if options.story_revision and story.story_revision != options.story_revision:
        raise StorySelectionChanged("The Process Story changed after this question was opened.")

    selection: dict[str, Any] = {
        "journey": {
            "journey_id": story.journey_id,
            "title": story.title,
            "summary": story.summary,
        },
        "investigation": {
            "business_context": _story_value(getattr(story, "business_context", None)),
            "lead_inference": _story_value(getattr(story, "inference", None)),
            "priority_finding_id": getattr(story, "priority_finding_id", None),
            # ponytail: cap prompt context; add retrieval only if real Stories exceed this usefully.
            "observations": [
                {
                    "finding_id": finding.finding_id,
                    "finding_type": finding.finding_type,
                    "title": finding.title,
                    "observed_fact": finding.observed_fact,
                    "affected_case_count": finding.affected_case_count,
                    "evidence_refs": [
                        reference.evidence_id
                        for reference in getattr(finding, "evidence_refs", [])
                    ],
                    "segment_concentration": _story_value(
                        getattr(finding, "segment_concentration", None)
                    ),
                    "limitations": list(getattr(finding, "limitations", [])),
                }
                for finding in story.findings[:8]
            ],
        },
    }
    if stage_id := selection_ids.get("active_stage_id"):
        stage = next((item for item in story.stages if item.stage_id == stage_id), None)
        if stage is None:
            raise StorySelectionChanged("The selected stage is not part of this Process Story.")
        selection["stage"] = {
            "stage_id": stage.stage_id,
            "label": stage.label,
            "activity_names": stage.activity_names,
        }
    if finding_id := selection_ids.get("active_finding_id"):
        finding = next((item for item in story.findings if item.finding_id == finding_id), None)
        if finding is None:
            raise StorySelectionChanged("The selected finding is not part of this Process Story.")
        selection["finding"] = {
            "finding_id": finding.finding_id,
            "finding_type": finding.finding_type,
            "title": finding.title,
            "observed_fact": finding.observed_fact,
            "stage_ids": finding.stage_ids,
            "affected_case_count": finding.affected_case_count,
        }
    if case_id := selection_ids.get("active_case_id"):
        case = LogProfileService().case_detail(log_id, case_id)
        if case is None:
            raise StorySelectionChanged("The selected case is not part of this generated event log.")
        selection["case"] = {
            "case_id": case.case_id,
            "event_count": case.event_count,
            "start_timestamp": case.start_timestamp,
            "end_timestamp": case.end_timestamp,
            "duration_seconds": case.duration_seconds,
            "variant": case.variant,
        }
    return ResolvedStoryRuntimeContext(
        prompt_context=selection,
        evidence_catalog=build_selected_story_evidence_catalog(
            story=story,
            active_stage_id=options.active_stage_id,
            active_finding_id=options.active_finding_id,
            active_case_id=options.active_case_id,
        ),
    )


def _story_value(value: Any) -> Any:
    if value is None or isinstance(value, (dict, list, str, int, float, bool)):
        return value
    return value.model_dump(mode="json")


def _response(
    result: RunResultResponse,
    runtime_status: str | None = None,
    polling_url: str | None = None,
    conversation_id: str | None = None,
) -> RuntimeQueryResponse:
    payload = result.model_dump(mode="json")
    return RuntimeQueryResponse(
        run_id=result.run_id,
        log_id=result.log_id,
        question=result.question,
        status=result.lifecycle_status,
        lifecycle_status=result.lifecycle_status,
        answer=result.answer,
        runtime_status=runtime_status or result.runtime_status,
        inference_status=result.inference_status,
        failure_code=result.failure_code,
        user_message=result.user_message,
        created_at=result.created_at,
        started_at=result.started_at,
        completed_at=result.completed_at,
        duration_ms=result.duration_ms,
        requires_approval=result.requires_approval,
        has_tool_proposal=result.has_tool_proposal,
        approval_id=result.approval_id,
        tool_proposal_id=result.tool_proposal_id,
        artifacts=[artifact.model_dump(mode="json") for artifact in result.artifacts],
        error=result.error.model_dump(mode="json") if result.error else None,
        polling_url=polling_url,
        run_url=polling_url,
        conversation_id=conversation_id,
        raw={
            "run": payload,
        },
    )
