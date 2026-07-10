from pathlib import Path
from typing import Any

from process_app.config import settings
from process_app.schemas.api_runtime import RuntimeQueryRequest, RuntimeQueryResponse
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
        uploaded_log = self.log_service.get_log(request.log_id)
        if uploaded_log is None:
            raise ValueError("Log not found")

        run = self.run_service.create_run(
            log_id=request.log_id,
            question=request.question,
            options=request.options,
        )
        run_id = run["run_id"]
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
            return _response(run_id, payload)
        except Exception as exc:
            self.run_service.fail_run(run_id, f"{type(exc).__name__}: {exc}")
            return RuntimeQueryResponse(
                run_id=run_id,
                status="failed",
                answer=None,
                runtime_status="failed",
                raw={"error": f"{type(exc).__name__}: {exc}"},
            )


def _response(run_id: str, payload: dict[str, Any]) -> RuntimeQueryResponse:
    final_answer = payload.get("final_answer") or {}
    return RuntimeQueryResponse(
        run_id=run_id,
        status=payload.get("runtime_status", "completed"),
        answer=final_answer.get("summary"),
        runtime_status=payload.get("runtime_status"),
        raw={
            "trace_id": payload.get("trace_id"),
            "notes": payload.get("notes", []),
            "business_action_executed": payload.get("business_action_executed"),
            "simulation_executed": payload.get("simulation_executed"),
            "exported_files": payload.get("exported_files", {}),
        },
    )
