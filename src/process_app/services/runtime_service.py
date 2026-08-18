import asyncio
from pathlib import Path
from typing import Any, Awaitable, Callable

from process_app.config import settings
from process_app.schemas.api_runtime import RuntimeQueryOptions, RuntimeQueryRequest, RuntimeQueryResponse
from process_app.services.app_settings_service import AppSettingsService
from process_app.services.approval_service import ApprovalService
from process_app.services.artifact_service import ArtifactService
from process_app.services.conversation_service import ConversationService
from process_app.services.document_service import DocumentService
from process_app.services.log_profile_service import LogProfileService
from process_app.services.log_service import LogService
from process_app.services.process_story_service import ProcessStoryService
from process_app.services.question_intent import asks_explicit_web
from process_app.services.run_cancellation import register_run_task, unregister_run_task
from process_app.services.run_service import RunService
from process_app.services.runtime_context import (
    ResolvedStoryRuntimeContext,
    StorySelectionChanged,
    _analysis_context,
    _build_agent_model,
    _build_web_evidence_provider,
    _continue_vague_process_question,
    _question_with_context,
    _resolve_story_selection as _resolve_story_selection_with,
    _response,
)
from process_app.services.runtime_failure import (
    classify_runtime_failure,
    runtime_failure_presentation,
)
from process_app.services.runtime_fallbacks import (
    _deterministic_runtime_fallback as _deterministic_runtime_fallback_with,
)
from process_app.services.runtime_fast_paths import (
    _ai_unavailable_runtime_result,
    _deterministic_cause_boundary_runtime_result,
    _deterministic_fast_runtime_result,
    _document_fast_runtime_result,
    _local_guardrail_runtime_result,
    _policy_compliance_fast_runtime_result,
    _story_selection_recovery_runtime_result,
    _time_budget_runtime_result,
    _user_safe_runtime_payload,
    _web_unavailable_runtime_result,
)
from process_app.services.runtime_grounding import (
    _eligible_for_single_call,
    _grounded_answer_cache_parameters,
    _question_story_catalog,
    _single_call_runtime_result as _single_call_runtime_result_with,
)
from process_app.services.runtime_story_evidence import build_selected_story_evidence_catalog
from orchestration.final_answer_composer import resolve_grounded_final_answer_from_context
from orchestration.process_intelligence_runtime import (
    ProcessIntelligenceRuntimeResult,
    run_process_intelligence_runtime,
)
from orchestration.runtime_event_log import RuntimeEventLogger


__all__ = [
    "ResolvedStoryRuntimeContext",
    "RuntimeService",
    "StorySelectionChanged",
    "_deterministic_runtime_fallback",
    "_eligible_for_single_call",
    "_grounded_answer_cache_parameters",
    "_question_story_catalog",
    "_resolve_story_selection",
    "_single_call_runtime_result",
    "build_selected_story_evidence_catalog",
]


def _resolve_story_selection(
    options: RuntimeQueryOptions,
    log_id: str,
) -> ResolvedStoryRuntimeContext | dict[str, Any]:
    return _resolve_story_selection_with(
        options,
        log_id,
        story_service_factory=ProcessStoryService,
        log_profile_service_factory=LogProfileService,
    )


def _deterministic_runtime_fallback(request: RuntimeQueryRequest) -> tuple[str, str]:
    return _deterministic_runtime_fallback_with(
        request,
        story_service_factory=ProcessStoryService,
    )


async def _single_call_runtime_result(*args: Any, **kwargs: Any) -> ProcessIntelligenceRuntimeResult | None:
    return await _single_call_runtime_result_with(
        *args,
        **kwargs,
        resolve_final_answer=resolve_grounded_final_answer_from_context,
    )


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
            active_filter = request.filter_context.model_dump(
                exclude_defaults=True,
                exclude_none=True,
            )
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
