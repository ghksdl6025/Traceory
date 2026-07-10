from datetime import UTC, datetime
from hashlib import sha1
from pathlib import Path

from process_app.config import settings
from process_app.schemas.api_runs import RunArtifact, RunArtifactListResponse


CONTENT_TYPES = {
    ".json": "application/json",
    ".jsonl": "application/x-ndjson",
    ".csv": "text/csv",
    ".png": "image/png",
    ".txt": "text/plain",
}


class ArtifactService:
    def list_artifacts(self, run_id: str) -> RunArtifactListResponse | None:
        run_dir = _run_dir(run_id)
        if not run_dir.exists():
            return None
        artifacts = [
            _artifact(run_id, path, run_dir)
            for path in sorted(run_dir.rglob("*"))
            if path.is_file() and not path.name.endswith(".tmp")
        ]
        return RunArtifactListResponse(run_id=run_id, artifacts=artifacts)

    def resolve_artifact(self, run_id: str, artifact_id: str) -> tuple[Path, RunArtifact] | None:
        listing = self.list_artifacts(run_id)
        if listing is None:
            return None
        for artifact in listing.artifacts:
            if artifact.artifact_id != artifact_id:
                continue
            path = (_run_dir(run_id) / artifact.relative_path).resolve()
            if not path.is_relative_to(_run_dir(run_id).resolve()):
                return None
            return path, artifact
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


def _run_dir(run_id: str) -> Path:
    return settings.runs_dir / run_id


def _artifact(run_id: str, path: Path, run_dir: Path) -> RunArtifact:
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
        created_at=datetime.fromtimestamp(stat.st_ctime, UTC).isoformat(),
        description=_description(path.name),
    )


def _kind(filename: str, suffix: str):
    if filename in {"run.json", "result.json", "artifacts.json", "errors.json"}:
        return "result_json"
    if suffix == ".jsonl":
        return "trace_jsonl"
    if suffix == ".csv" and "summary" in filename:
        return "summary_csv"
    if suffix == ".csv":
        return "trace_csv"
    if suffix == ".png":
        return "visualization_png"
    return "other"


def _description(filename: str) -> str | None:
    return {
        "run.json": "Run lifecycle metadata.",
        "result.json": "Normalized runtime result.",
        "events.jsonl": "Runtime trace events.",
        "artifacts.json": "Runtime artifact metadata.",
        "errors.json": "Run failure details.",
        "continuation_events.jsonl": "Approval and tool proposal continuation events.",
    }.get(filename)
