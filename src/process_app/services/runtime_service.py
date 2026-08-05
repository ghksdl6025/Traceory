import json
from pathlib import Path
from typing import Any, Callable, Awaitable

from process_app.config import settings
from process_app.schemas.api_runtime import RuntimeQueryRequest, RuntimeQueryResponse
from process_app.schemas.api_runs import RunResultResponse
from process_app.services.conversation_service import ConversationService
from process_app.services.app_settings_service import AppSettingsService
from process_app.services.log_service import LogService
from process_app.services.log_profile_service import LogProfileService
from process_app.services.document_service import DocumentService
from process_app.services.process_story_service import ProcessStoryError, ProcessStoryService
from process_app.services.run_service import RunService

# The API layer intentionally keeps the core runtime import in this file only.
from orchestration.process_intelligence_runtime import run_process_intelligence_runtime


class RuntimeService:
    def __init__(
        self,
        run_service: RunService | None = None,
        log_service: LogService | None = None,
        conversation_service: ConversationService | None = None,
    ) -> None:
        self.run_service = run_service or RunService()
        self.log_service = log_service or LogService()
        self.conversation_service = conversation_service or ConversationService()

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
        request = request.model_copy(
            update={
                "conversation_id": conversation_id,
                "options": {
                    **request.options,
                    "conversation_id": conversation_id,
                    "filter_context": request.filter_context.model_dump(exclude_none=True),
                },
            }
        )
        run = self.run_service.create_run(
            log_id=request.log_id,
            question=request.question,
            options=request.options,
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
        uploaded_log = self.log_service.get_log(request.log_id)
        if uploaded_log is None:
            self.run_service.fail_run(run_id, "Log not found", error_type="ValueError")
            return

        self.run_service.mark_run_running(run_id)
        try:
            app_settings = AppSettingsService()
            use_web_evidence = bool(request.options.get("use_web_evidence", True))
            force_web_followup = bool(request.options.get("force_web_followup", False))
            story_selection = _resolve_story_selection(request.options, request.log_id)
            runtime_question = _question_with_context(
                question=request.question,
                conversation_id=request.conversation_id,
                uploaded_log=uploaded_log,
                filter_context=request.filter_context,
                response_language=request.options.get("response_language"),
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
            result = await run_process_intelligence_runtime(
                user_input=runtime_question,
                proposal_store_path=settings.proposal_store_path,
                export_trace_dir=settings.artifacts_dir / run_id,
                event_log_path=event_log_path,
                documentation_path=documentation_path.resolve() if documentation_path else None,
                analysis_context=analysis_context,
                web_evidence_provider=_build_web_evidence_provider(use_web_evidence),
                force_web_followup=force_web_followup,
                allow_custom_function_generation=bool(
                    request.options.get("allow_custom_function_generation", False)
                ),
                custom_function_generation_decision=request.options.get(
                    "custom_function_generation_decision"
                ),
                approval_decision=request.options.get("approval_decision"),
                model=agent_model,
            )
            payload = result.model_dump(mode="json")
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
        except Exception as exc:
            self.run_service.fail_run(
                run_id,
                str(exc),
                error_type=type(exc).__name__,
            )
            if request.conversation_id:
                self.conversation_service.append(
                    request.conversation_id,
                    role="assistant",
                    text=f"Runtime failed: {exc}",
                    run_id=run_id,
                    status="failed",
                )


def _build_web_evidence_provider(enabled: bool) -> Any | None:
    app_settings = AppSettingsService()
    if not enabled or not app_settings.get_openai_api_key():
        return None

    from web_evidence.openai_provider import OpenAIWebEvidenceProvider
    from web_evidence.cached_provider import CachedWebEvidenceProvider

    return CachedWebEvidenceProvider(
        OpenAIWebEvidenceProvider(model=app_settings.get_openai_model()),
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
        context.append(f"User-confirmed process context: {uploaded_log.process_context.summary}")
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


def _resolve_story_selection(options: dict[str, Any], log_id: str) -> dict[str, Any]:
    """Resolve contextual Ask IDs against the Journey-owned Process Story."""
    journey_id = options.get("journey_id")
    selection_ids = {
        key: options.get(key)
        for key in ("active_stage_id", "active_finding_id", "active_case_id")
        if options.get(key) is not None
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
            story = ProcessStoryService().get_for_log(log_id)
        else:
            story = ProcessStoryService().get(journey_id)
    except ProcessStoryError as exc:
        raise ValueError(str(exc)) from exc
    if story.generated_log_id != log_id:
        raise ValueError("The selected Journey belongs to a different generated event log.")

    selection: dict[str, Any] = {
        "journey": {
            "journey_id": story.journey_id,
            "title": story.title,
            "summary": story.summary,
        }
    }
    if stage_id := selection_ids.get("active_stage_id"):
        stage = next((item for item in story.stages if item.stage_id == stage_id), None)
        if stage is None:
            raise ValueError("The selected stage is not part of this Process Story.")
        selection["stage"] = {
            "stage_id": stage.stage_id,
            "label": stage.label,
            "activity_names": stage.activity_names,
        }
    if finding_id := selection_ids.get("active_finding_id"):
        finding = next((item for item in story.findings if item.finding_id == finding_id), None)
        if finding is None:
            raise ValueError("The selected finding is not part of this Process Story.")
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
            raise ValueError("The selected case is not part of this generated event log.")
        selection["case"] = {
            "case_id": case.case_id,
            "event_count": case.event_count,
            "start_timestamp": case.start_timestamp,
            "end_timestamp": case.end_timestamp,
            "duration_seconds": case.duration_seconds,
            "variant": case.variant,
        }
    return selection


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
