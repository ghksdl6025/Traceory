from pathlib import Path
import csv
import hashlib
from io import BytesIO
import re
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import UploadFile

from process_app.config import settings
from process_app.schemas.api_log_profile import (
    LogColumnMapping,
    LogValidationIssue,
    MilestonePreviewRequest,
)
from process_app.schemas.api_logs import LogProcessContext, LogUploadResponse
from process_app.storage.file_store import JsonFileStore
from process_app.storage.paths import ensure_app_dirs
from tools.event_log_io import detect_delimited_text_format, read_event_log


class LogUploadError(ValueError):
    def __init__(self, error_code: str, message: str) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message


class LogService:
    def __init__(self, store: JsonFileStore | None = None) -> None:
        ensure_app_dirs()
        self.store = store or JsonFileStore(settings.data_dir / "logs_index.json")

    def save_upload(self, file: UploadFile) -> LogUploadResponse:
        log_id = uuid4().hex
        filename = _safe_filename(file.filename or "event_log.csv")
        extension = Path(filename).suffix.lower()
        allowed = {item.lower() for item in settings.allowed_upload_extensions}
        if extension not in allowed:
            raise LogUploadError(
                "unsupported_file_type",
                f"Unsupported upload type '{extension or 'none'}'. Allowed: {', '.join(sorted(allowed))}.",
            )

        stored_path = settings.uploads_dir / f"{log_id}_{filename}"
        max_bytes = settings.max_upload_size_mb * 1024 * 1024
        bytes_written = 0
        digest = hashlib.sha256()
        with stored_path.open("wb") as target:
            while chunk := file.file.read(1024 * 1024):
                bytes_written += len(chunk)
                if bytes_written > max_bytes:
                    target.close()
                    stored_path.unlink(missing_ok=True)
                    raise LogUploadError(
                        "upload_too_large",
                        f"Upload exceeds {settings.max_upload_size_mb} MB.",
                    )
                target.write(chunk)
                digest.update(chunk)

        content_hash = digest.hexdigest()
        existing = self._all_with_identity()
        duplicate = next(
            (
                payload for payload in existing.values()
                if payload.get("original_filename") == filename
                and payload.get("content_hash") == content_hash
                and Path(payload.get("stored_path", "")).is_file()
            ),
            None,
        )
        if duplicate:
            stored_path.unlink(missing_ok=True)
            return LogUploadResponse(**duplicate)

        metadata = _detect_metadata(stored_path)
        activity_labels = metadata.pop("_activity_labels", [])
        payload = {
            "log_id": log_id,
            "original_filename": filename,
            "stored_path": str(stored_path),
            "file_size_bytes": stored_path.stat().st_size,
            "created_at": datetime.now(UTC).isoformat(),
            "content_hash": content_hash,
            "version": 1 + max(
                (
                    int(item.get("version", 1)) for item in existing.values()
                    if item.get("original_filename") == filename
                ),
                default=0,
            ),
            **metadata,
        }
        payload["process_context"] = _guess_process_context(
            filename,
            payload.get("columns", []),
            activity_labels,
        )
        same_content = max(
            (item for item in existing.values() if item.get("content_hash") == content_hash),
            key=lambda item: item.get("created_at", ""),
            default=None,
        )
        if same_content:
            payload["column_mapping"] = same_content.get("column_mapping")
            payload["process_context"] = same_content.get("process_context", payload["process_context"])
        self.store.set(log_id, payload)
        return LogUploadResponse(**payload)

    def get_log(self, log_id: str) -> LogUploadResponse | None:
        payload = self._all_with_identity().get(log_id)
        return LogUploadResponse(**payload) if payload else None

    def save_generated_event_log(
        self,
        *,
        source_log_id: str,
        filename: str,
        content: bytes,
        warnings: list[LogValidationIssue],
        transformation_type: str = "milestone_to_event_log",
    ) -> LogUploadResponse:
        generated = self.save_upload(
            UploadFile(filename=_safe_filename(filename), file=BytesIO(content))
        )
        payload = self.store.get(generated.log_id)
        if payload is None:
            raise LogUploadError("generated_log_missing", "Generated event log was not stored.")
        payload["source_log_id"] = source_log_id
        payload["transformation_type"] = transformation_type
        payload["transformation_warnings"] = [
            warning.model_dump(mode="json") for warning in warnings
        ]
        payload["column_mapping"] = LogColumnMapping(
            case_id_column="case_id",
            activity_column="activity",
            timestamp_column="timestamp",
        ).model_dump(mode="json")
        self.store.set(generated.log_id, payload)
        return LogUploadResponse(**payload)

    def save_milestone_mapping(
        self,
        log_id: str,
        mapping: MilestonePreviewRequest,
    ) -> None:
        payload = self.store.get(log_id)
        if payload is None:
            return
        payload["milestone_mapping"] = mapping.model_dump(mode="json")
        self.store.set(log_id, payload)

    def delete_log(self, log_id: str) -> bool:
        payload = self.store.get(log_id)
        if payload is None:
            return False
        Path(payload["stored_path"]).unlink(missing_ok=True)
        return self.store.delete(log_id)

    def list_logs(self, limit: int = 20) -> list[LogUploadResponse]:
        logs = [LogUploadResponse(**payload) for payload in self._all_with_identity().values()]
        logs.sort(key=lambda item: item.created_at, reverse=True)
        return logs[:limit]

    def save_column_mapping(self, log_id: str, mapping: LogColumnMapping) -> LogUploadResponse | None:
        payload = self.store.get(log_id)
        if payload is None:
            return None
        serialized_mapping = mapping.model_dump(mode="json")
        if payload.get("column_mapping") != serialized_mapping:
            payload["process_context"] = _guess_process_context(
                payload.get("original_filename", "event_log.csv"),
                payload.get("columns", []),
                [],
            )
        payload["column_mapping"] = serialized_mapping
        self.store.set(log_id, payload)
        return LogUploadResponse(**payload)

    def save_process_context(self, log_id: str, context: LogProcessContext) -> LogUploadResponse | None:
        payload = self.store.get(log_id)
        if payload is None:
            return None
        payload["process_context"] = context.model_dump(mode="json")
        self.store.set(log_id, payload)
        return LogUploadResponse(**payload)

    def _all_with_identity(self) -> dict:
        payloads = self.store.all()
        changed = False
        for payload in payloads.values():
            if not payload.get("content_hash"):
                path = Path(payload.get("stored_path", ""))
                if path.exists():
                    payload["content_hash"] = _file_sha256(path)
                    changed = True
        groups: dict[str, list[dict]] = {}
        for payload in payloads.values():
            groups.setdefault(payload.get("original_filename", "event_log.csv"), []).append(payload)
        for items in groups.values():
            for version, payload in enumerate(sorted(items, key=lambda item: item.get("created_at", "")), 1):
                if payload.get("version") != version:
                    payload["version"] = version
                    changed = True
        if changed:
            for log_id, payload in payloads.items():
                self.store.set(log_id, payload)
        return payloads


def _detect_metadata(path: Path) -> dict:
    detected_format = path.suffix.lower().lstrip(".") or "unknown"
    if detected_format not in {"csv", "xlsx"}:
        return {"detected_format": detected_format, "columns": [], "row_count": None}

    if detected_format == "xlsx":
        try:
            frame = read_event_log(path)
        except Exception:
            return {"detected_format": "xlsx", "columns": [], "row_count": None}
        return _metadata_for_columns(
            detected_format="xlsx",
            columns=[str(column) for column in frame.columns],
            row_count=len(frame),
        )

    try:
        text_format = detect_delimited_text_format(path)
        with path.open(newline="", encoding=text_format.encoding) as handle:
            reader = csv.reader(handle, delimiter=text_format.delimiter)
            first_row = next(reader, [])
            columns = (
                first_row
                if text_format.has_header
                else [f"Column {index}" for index in range(1, len(first_row) + 1)]
            )
            row_count = sum(1 for _ in reader) + (0 if text_format.has_header else bool(first_row))
    except (UnicodeDecodeError, csv.Error):
        return {"detected_format": "csv", "columns": [], "row_count": None}

    metadata = _metadata_for_columns(
        detected_format="csv",
        columns=columns,
        row_count=row_count,
    )
    metadata.update(
        csv_delimiter=text_format.delimiter,
        text_encoding=text_format.encoding,
        header_detected=text_format.has_header,
    )
    return metadata


def _metadata_for_columns(
    *,
    detected_format: str,
    columns: list[str],
    row_count: int,
) -> dict:
    return {
        "detected_format": detected_format,
        "columns": columns,
        "row_count": row_count,
        "detected_case_column": _first_matching_column(
            columns,
            ["case_id", "case id", "case:concept:name", "case", "id"],
        ),
        "detected_activity_column": _first_matching_column(
            columns,
            ["activity", "activity_name", "activity name", "concept:name", "task"],
        ),
        "detected_timestamp_column": _first_matching_column(
            columns,
            ["timestamp", "complete timestamp", "completetime", "time:timestamp", "event_time", "time"],
        ),
        "detected_resource_column": _first_matching_column(
            columns,
            ["resource", "org:resource", "user", "assignee", "owner"],
        ),
    }


def _safe_filename(filename: str) -> str:
    name = Path(filename).name.strip() or "event_log.csv"
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)


def _first_matching_column(columns: list[str], candidates: list[str]) -> str | None:
    by_lower = {_column_key(column): column for column in columns}
    for candidate in candidates:
        key = _column_key(candidate)
        if key in by_lower:
            return by_lower[key]
    return None


def _column_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _guess_process_context(filename: str, columns: list[str], activities: list[str]) -> dict:
    return {
        "summary": "Process context has not been inferred yet. Ask AI to inspect the activity names, or describe the process manually.",
        "suggested_kpis": [],
    }
