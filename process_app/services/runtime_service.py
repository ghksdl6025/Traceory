from pathlib import Path
from typing import Any, Callable, Awaitable

from process_app.config import settings
from process_app.schemas.api_runtime import RuntimeQueryRequest, RuntimeQueryResponse
from process_app.schemas.api_runs import RunResultResponse
from process_app.services.log_service import LogService
from process_app.services.run_service import RunService

# The API layer intentionally keeps the core runtime import in this file only.
from orchestration.process_intelligence_runtime import run_process_intelligence_runtime


class RuntimeService:
    def __init__(
        self,
        run_service: RunService | None = None,
        log_service: LogService | None = None,
    ) -> None:
        self.run_service = run_service or RunService()
        self.log_service = log_service or LogService()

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
            )

        await self.execute_runtime_run(run_id, request)
        return _response(self.run_service.get_run_result(run_id))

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
            result = await run_process_intelligence_runtime(
                user_input=request.question,
                proposal_store_path=settings.proposal_store_path,
                export_trace_dir=settings.artifacts_dir / run_id,
                event_log_path=Path(uploaded_log.stored_path),
                force_web_followup=bool(request.options.get("force_web_followup", False)),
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
        except Exception as exc:
            self.run_service.fail_run(
                run_id,
                str(exc),
                error_type=type(exc).__name__,
            )


def _response(
    result: RunResultResponse,
    runtime_status: str | None = None,
    polling_url: str | None = None,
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
        raw={
            "run": payload,
        },
    )
