from pathlib import Path
from typing import Any, Callable, Awaitable

from process_app.config import settings
from process_app.schemas.api_runtime import RuntimeQueryRequest, RuntimeQueryResponse
from process_app.schemas.api_runs import RunResultResponse
from process_app.services.conversation_service import ConversationService
from process_app.services.app_settings_service import AppSettingsService
from process_app.services.log_service import LogService
from process_app.services.run_service import RunService

# The API layer intentionally keeps the core runtime import in this file only.
from orchestration.process_intelligence_runtime import run_process_intelligence_runtime


WEB_EVIDENCE_KEYWORDS = (
    "web",
    "internet",
    "online",
    "external",
    "market",
    "industry",
    "benchmark",
)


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

    async def run_query(self, request: RuntimeQueryRequest) -> RuntimeQueryResponse:
        return await self.submit_runtime_query(request)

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
                "options": {**request.options, "conversation_id": conversation_id},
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
            use_web_evidence = bool(
                request.options.get("use_web_evidence")
                or _question_requests_web_evidence(request.question)
            )
            force_web_followup = bool(
                request.options.get("force_web_followup") or use_web_evidence
            )
            runtime_question = _question_with_context(
                question=request.question,
                conversation_id=request.conversation_id,
                uploaded_log=uploaded_log,
            )

            result = await run_process_intelligence_runtime(
                user_input=runtime_question,
                proposal_store_path=settings.proposal_store_path,
                export_trace_dir=settings.artifacts_dir / run_id,
                event_log_path=Path(uploaded_log.stored_path),
                web_evidence_provider=_build_web_evidence_provider(use_web_evidence),
                force_web_followup=force_web_followup,
                allow_custom_function_generation=bool(
                    request.options.get("allow_custom_function_generation", False)
                ),
                custom_function_generation_decision=request.options.get(
                    "custom_function_generation_decision"
                ),
                approval_decision=request.options.get("approval_decision"),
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


def _question_requests_web_evidence(question: str) -> bool:
    lowered = question.lower()
    return any(keyword in lowered for keyword in WEB_EVIDENCE_KEYWORDS)


def _build_web_evidence_provider(enabled: bool) -> Any | None:
    app_settings = AppSettingsService()
    if not enabled or not app_settings.get_openai_api_key():
        return None

    from web_evidence.openai_provider import OpenAIWebEvidenceProvider

    return OpenAIWebEvidenceProvider(model=app_settings.get_openai_model())


def _question_with_context(
    question: str,
    conversation_id: str | None,
    uploaded_log: Any,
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
    if recent_turns:
        context.append("Recent conversation:\n" + "\n".join(recent_turns))
    context.append(f"Current question: {question}")
    return "\n".join(context)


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
