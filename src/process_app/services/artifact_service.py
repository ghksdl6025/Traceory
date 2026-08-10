import json
import logging
from collections.abc import Mapping
from datetime import UTC, datetime
from hashlib import sha1
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from process_app.config import settings
from process_app.schemas.api_runs import RunArtifact, RunArtifactListResponse
from process_app.storage.file_store import write_json_atomic


LOGGER = logging.getLogger(__name__)
ARTIFACT_LIST = TypeAdapter(list[RunArtifact])
CONTROL_FILES = {
    "run.json",
    "result.json",
    "artifacts.json",
    "errors.json",
    "events.jsonl",
    "continuation_events.jsonl",
    "analysis_input.csv",
}
CONTENT_TYPES = {
    ".json": "application/json",
    ".jsonl": "application/x-ndjson",
    ".csv": "text/csv",
    ".png": "image/png",
    ".txt": "text/plain",
    ".mmd": "text/plain",
    ".html": "text/html",
}


class ArtifactService:
    def artifact_root(self, run_id: str) -> Path:
        return self._run_dir(run_id) / "artifacts"

    def index_exported_files(
        self,
        run_id: str,
        exported_files: Mapping[str, str],
    ) -> list[RunArtifact]:
        run_dir = self._run_dir(run_id).resolve()
        artifact_root = self.artifact_root(run_id).resolve()
        artifacts: list[RunArtifact] = []
        seen: set[Path] = set()

        for value in exported_files.values():
            try:
                path = Path(value).resolve(strict=True)
                if (
                    path in seen
                    or not path.is_file()
                    or not path.is_relative_to(artifact_root)
                    or path.name in CONTROL_FILES
                    or path.name.endswith(".tmp")
                ):
                    raise ValueError("path is not a downloadable run artifact")
                artifact = self._artifact(run_id, path, run_dir)
            except (OSError, TypeError, ValueError) as exc:
                LOGGER.warning("Ignoring invalid exported artifact %r: %s", value, exc)
                continue
            seen.add(path)
            artifacts.append(artifact)

        artifacts.sort(key=lambda item: item.relative_path)
        self.write_index(run_id, artifacts)
        return artifacts

    def write_index(self, run_id: str, artifacts: list[RunArtifact]) -> None:
        write_json_atomic(
            self._run_dir(run_id) / "artifacts.json",
            [artifact.model_dump(mode="json") for artifact in artifacts],
        )

    def write_empty_index_if_missing(self, run_id: str) -> None:
        if not (self._run_dir(run_id) / "artifacts.json").exists():
            self.write_index(run_id, [])

    def list_artifacts(self, run_id: str) -> RunArtifactListResponse | None:
        run_dir = self._run_dir(run_id)
        if not run_dir.exists():
            return None
        index_path = run_dir / "artifacts.json"
        if not index_path.exists():
            return RunArtifactListResponse(run_id=run_id)
        try:
            artifacts = ARTIFACT_LIST.validate_python(
                json.loads(index_path.read_text(encoding="utf-8"))
            )
        except (OSError, json.JSONDecodeError, ValidationError) as exc:
            LOGGER.warning("Could not read artifact index for run %s: %s", run_id, exc)
            return RunArtifactListResponse(run_id=run_id)

        available = [
            artifact
            for artifact in artifacts
            if self._resolve_indexed_path(run_id, artifact) is not None
        ]
        return RunArtifactListResponse(run_id=run_id, artifacts=available)

    def resolve_artifact(self, run_id: str, artifact_id: str) -> tuple[Path, RunArtifact] | None:
        listing = self.list_artifacts(run_id)
        if listing is None:
            return None
        for artifact in listing.artifacts:
            if artifact.artifact_id == artifact_id:
                path = self._resolve_indexed_path(run_id, artifact)
                return (path, artifact) if path is not None else None
        return None

    def list_visualizations(self, run_id: str) -> RunArtifactListResponse | None:
        listing = self.list_artifacts(run_id)
        if listing is None:
            return None
        return RunArtifactListResponse(
            run_id=run_id,
            artifacts=[
                artifact for artifact in listing.artifacts if artifact.kind == "visualization_png"
            ],
        )

    def _run_dir(self, run_id: str) -> Path:
        return settings.runs_dir / run_id

    def _resolve_indexed_path(self, run_id: str, artifact: RunArtifact) -> Path | None:
        artifact_root = self.artifact_root(run_id).resolve()
        try:
            path = (self._run_dir(run_id) / artifact.relative_path).resolve(strict=True)
        except OSError:
            return None
        if (
            not path.is_file()
            or not path.is_relative_to(artifact_root)
            or path.name in CONTROL_FILES
            or path.name.endswith(".tmp")
        ):
            return None
        return path

    def _artifact(self, run_id: str, path: Path, run_dir: Path) -> RunArtifact:
        relative_path = path.relative_to(run_dir).as_posix()
        stat = path.stat()
        return RunArtifact(
            artifact_id=sha1(relative_path.encode("utf-8")).hexdigest()[:16],
            run_id=run_id,
            kind=_kind(path.name, path.suffix.lower()),
            filename=path.name,
            relative_path=relative_path,
            content_type=CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream"),
            size_bytes=stat.st_size,
            created_at=datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(),
            description=_description(path.name),
        )


def _kind(filename: str, suffix: str):
    if filename == "runtime_events.jsonl":
        return "trace_jsonl"
    if filename == "runtime_events.csv":
        return "trace_csv"
    if filename == "activity_summary.csv":
        return "summary_csv"
    if suffix == ".png":
        return "visualization_png"
    return "other"


def _description(filename: str) -> str | None:
    descriptions = {
        "runtime_events.jsonl": "Runtime trace events in JSON Lines format.",
        "runtime_events.csv": "Runtime trace events in CSV format.",
        "activity_summary.csv": "Runtime activity frequency and timing summary.",
        "runtime_trace.mmd": "Mermaid representation of the runtime trace.",
        "runtime_trace.html": "Human-readable runtime trace report.",
        "runtime_process_model_diagnostics.txt": "Visualization generation diagnostics.",
    }
    if filename.startswith("runtime_process_model_") and filename.endswith(".png"):
        return "Runtime process visualization."
    return descriptions.get(filename)
