import json
from datetime import UTC, datetime
from time import perf_counter
from typing import Any
from uuid import uuid4

from process_app.config import settings
from process_app.schemas.api_runs import (
    RunArtifact,
    RunError,
    RunEventsResponse,
    RunFailureCode,
    RunRecord,
    RunResultResponse,
)
from process_app.services.artifact_service import ArtifactService
from process_app.storage.file_store import write_json_atomic
from process_app.storage.paths import ensure_app_dirs


class RunService:
    def __init__(self, artifact_service: ArtifactService | None = None) -> None:
        ensure_app_dirs()
        self.artifact_service = artifact_service or ArtifactService()
        self._started_perf: dict[str, float] = {}

    def create_run(self, *, log_id: str, question: str, options: dict) -> RunRecord:
        run_id = uuid4().hex
        now = _now()
        run = RunRecord(
            run_id=run_id,
            log_id=log_id,
            question=question,
            options=options,
            lifecycle_status="queued",
            created_at=now,
            updated_at=now,
        )
        self._run_dir(run_id).mkdir(parents=True, exist_ok=True)
        self._write_json(run_id, "run.json", run.model_dump(mode="json"))
        return run

    def mark_run_running(self, run_id: str) -> RunRecord:
        run = self._require_run(run_id)
        now = _now()
        run.lifecycle_status = "running"
        run.started_at = run.started_at or now
        run.updated_at = now
        self._write_run(run)
        self._started_perf[run_id] = perf_counter()
        return run

    def request_cancel(self, run_id: str) -> RunResultResponse:
        run = self._require_run(run_id)
        if run.lifecycle_status in {"completed", "failed", "cancelled"}:
            return self.get_run_result(run_id) or self._result_from_run(run)
        run.lifecycle_status = "cancelling"
        run.updated_at = _now()
        self._write_run(run)
        return self._result_from_run(run)

    def cancellation_requested(self, run_id: str) -> bool:
        run = self.get_run(run_id)
        return run is not None and run.lifecycle_status in {"cancelling", "cancelled"}

    def cancel_run(self, run_id: str) -> RunResultResponse:
        run = self._require_run(run_id)
        if run.lifecycle_status == "cancelled":
            return self.get_run_result(run_id) or self._result_from_run(run)
        now = _now()
        run.lifecycle_status = "cancelled"
        run.completed_at = now
        run.updated_at = now
        run.duration_ms = self._duration_ms(run_id)
        self._write_run(run)
        result = self._result_from_run(run).model_copy(update={
            "runtime_status": "cancelled",
            "user_message": "Analysis stopped. Your Process Story and verified evidence are unchanged.",
            "answer": "Analysis stopped. Your Process Story and verified evidence are unchanged.",
        })
        self._write_json(run_id, "result.json", result.model_dump(mode="json"))
        self.artifact_service.write_empty_index_if_missing(run_id)
        return result

    def complete_run(self, run_id: str, result: dict) -> RunResultResponse:
        run = self._require_run(run_id)
        if run.lifecycle_status in {"cancelling", "cancelled"}:
            return self.cancel_run(run_id)
        run.duration_ms = self._duration_ms(run_id)
        artifacts = self.artifact_service.index_exported_files(
            run_id, result.get("exported_files") or {}
        )
        normalized = normalize_runtime_result(run, result, artifacts=artifacts)
        run.lifecycle_status = "completed"
        run.completed_at = normalized.completed_at
        run.updated_at = normalized.completed_at or _now()
        run.duration_ms = normalized.duration_ms
        run.approval_id = normalized.approval_id

        self._write_json(run_id, "result.json", normalized.model_dump(mode="json"))
        runtime_events = result.get("runtime_events") or []
        if runtime_events or not (self._run_dir(run_id) / "events.jsonl").exists():
            self._write_events(run_id, runtime_events)
        self._write_run(run)
        return normalized

    def fail_run(
        self,
        run_id: str,
        error: str,
        error_type: str | None = None,
        *,
        user_message: str | None = None,
        inference_status: str | None = None,
        failure_code: RunFailureCode = "runtime_failed",
    ) -> RunResultResponse:
        run = self._require_run(run_id)
        if run.lifecycle_status in {"cancelling", "cancelled"}:
            return self.cancel_run(run_id)
        now = _now()
        run.lifecycle_status = "failed"
        run.completed_at = now
        run.updated_at = now
        run.duration_ms = self._duration_ms(run_id)
        run.error = RunError(error_type=error_type, message=error)
        self._write_run(run)
        self._write_json(run_id, "errors.json", run.error.model_dump(mode="json"))
        result = self._result_from_run(run).model_copy(
            update={
                "runtime_status": "failed",
                "inference_status": inference_status,
                "failure_code": failure_code,
                "user_message": user_message,
                "answer": user_message,
                "error": None,
            }
        )
        self._write_json(run_id, "result.json", result.model_dump(mode="json"))
        if not (self._run_dir(run_id) / "events.jsonl").exists():
            self._write_events(run_id, [])
        self.artifact_service.write_empty_index_if_missing(run_id)
        return result

    def get_run(self, run_id: str) -> RunRecord | None:
        payload = self._read_json(run_id, "run.json")
        return RunRecord.model_validate(payload) if payload else None

    def get_run_result(self, run_id: str) -> RunResultResponse | None:
        payload = self._read_json(run_id, "result.json")
        if payload:
            result = RunResultResponse.model_validate(payload)
            listing = self.artifact_service.list_artifacts(run_id)
            return result.model_copy(
                update={"artifacts": listing.artifacts if listing else []}
            )
        run = self.get_run(run_id)
        return self._result_from_run(run) if run else None

    def list_runs(self, limit: int = 50) -> list[RunResultResponse]:
        runs = [
            result
            for run_json in settings.runs_dir.glob("*/run.json")
            if (result := self.get_run_result(run_json.parent.name)) is not None
        ]
        runs.sort(key=lambda run: run.created_at, reverse=True)
        return runs[:limit]

    def list_run_events(self, run_id: str) -> RunEventsResponse:
        path = self._run_dir(run_id) / "events.jsonl"
        events = []
        if path.exists():
            events = [
                json.loads(line)
                for line in path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
        return RunEventsResponse(
            run_id=run_id,
            status="available" if events else "empty",
            events=events,
        )

    def append_run_event(self, run_id: str, event: dict) -> None:
        path = self._run_dir(run_id) / "events.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")

    def add_continuation_event(self, *, key: str, value: str, event: dict[str, Any]) -> None:
        for run_json in settings.runs_dir.glob("*/run.json"):
            run_id = run_json.parent.name
            result = self.get_run_result(run_id)
            if result is None or getattr(result, key, None) != value:
                continue

            path = self._run_dir(run_id) / "continuation_events.jsonl"
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event) + "\n")
            return

    def _run_dir(self, run_id: str):
        return settings.runs_dir / run_id

    def _require_run(self, run_id: str) -> RunRecord:
        run = self.get_run(run_id)
        if run is None:
            raise ValueError("Run not found")
        return run

    def _write_run(self, run: RunRecord) -> None:
        self._write_json(run.run_id, "run.json", run.model_dump(mode="json"))

    def _write_json(self, run_id: str, filename: str, payload: dict | list) -> None:
        write_json_atomic(self._run_dir(run_id) / filename, payload)

    def _read_json(self, run_id: str, filename: str):
        path = self._run_dir(run_id) / filename
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def _write_events(self, run_id: str, events: list[dict]) -> None:
        text = "".join(json.dumps(event) + "\n" for event in events)
        (self._run_dir(run_id) / "events.jsonl").write_text(text, encoding="utf-8")

    def _duration_ms(self, run_id: str) -> int | None:
        started = self._started_perf.get(run_id)
        if started is None:
            return None
        return int((perf_counter() - started) * 1000)

    def _result_from_run(self, run: RunRecord) -> RunResultResponse:
        return RunResultResponse(**run.model_dump(mode="json"))


def normalize_runtime_result(
    run: RunRecord,
    payload: dict,
    *,
    artifacts: list[RunArtifact] | None = None,
) -> RunResultResponse:
    final_answer = payload.get("final_answer") or {}
    approval = payload.get("approval_request") or {}
    followup = payload.get("followup_result") or {}
    metadata = followup.get("metadata") or {}
    completed_at = _now()

    data = run.model_dump(mode="json")
    data.update(
        {
            "lifecycle_status": "completed",
            "completed_at": completed_at,
            "updated_at": completed_at,
            "duration_ms": run.duration_ms,
            "runtime_status": payload.get("runtime_status"),
            "inference_status": payload.get("inference_status", "generated"),
            "failure_code": payload.get("failure_code"),
            "user_message": payload.get("user_message"),
            "answer": final_answer.get("summary"),
            "requires_approval": bool(payload.get("approval_required")),
            "has_tool_proposal": bool(metadata.get("proposal_id")),
            "approval_id": approval.get("approval_id") or metadata.get("approval_id"),
            "tool_proposal_id": metadata.get("proposal_id"),
            "artifacts": artifacts or [],
        }
    )
    return RunResultResponse(**data)

def _now() -> str:
    return datetime.now(UTC).isoformat()
