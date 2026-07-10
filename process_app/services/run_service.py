from datetime import UTC, datetime
from uuid import uuid4

from process_app.config import settings
from process_app.schemas.api_runs import RunArtifactsResponse, RunEventsResponse
from process_app.storage.file_store import JsonFileStore
from process_app.storage.paths import ensure_app_dirs


class RunService:
    def __init__(self, store: JsonFileStore | None = None) -> None:
        ensure_app_dirs()
        self.store = store or JsonFileStore(settings.runs_dir / "runs_index.json")

    def create_run(self, *, log_id: str, question: str, options: dict) -> dict:
        run_id = uuid4().hex
        run = {
            "run_id": run_id,
            "log_id": log_id,
            "question": question,
            "options": options,
            "status": "running",
            "created_at": _now(),
            "updated_at": _now(),
            "result": None,
        }
        self.store.set(run_id, run)
        return run

    def complete_run(self, run_id: str, result: dict) -> dict:
        run = self.store.get(run_id)
        if run is None:
            raise ValueError("Run not found")
        run.update(
            {
                "status": result.get("runtime_status", "completed"),
                "updated_at": _now(),
                "result": result,
            }
        )
        self.store.set(run_id, run)
        return run

    def fail_run(self, run_id: str, error: str) -> dict:
        run = self.store.get(run_id)
        if run is None:
            raise ValueError("Run not found")
        run.update({"status": "failed", "updated_at": _now(), "error": error})
        self.store.set(run_id, run)
        return run

    def get_run(self, run_id: str) -> dict | None:
        return self.store.get(run_id)

    def get_events(self, run_id: str) -> RunEventsResponse:
        run = self.store.get(run_id) or {}
        result = run.get("result") or {}
        events = result.get("runtime_events") or []
        return RunEventsResponse(
            run_id=run_id,
            status="available" if events else "empty",
            events=events,
        )

    def get_artifacts(self, run_id: str) -> RunArtifactsResponse:
        run = self.store.get(run_id) or {}
        result = run.get("result") or {}
        return RunArtifactsResponse(
            run_id=run_id,
            status="available" if result.get("exported_files") else "empty",
            artifacts=result.get("exported_files") or {},
        )


def _now() -> str:
    return datetime.now(UTC).isoformat()
