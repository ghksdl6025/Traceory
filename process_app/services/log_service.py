from pathlib import Path
import csv
import shutil
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import UploadFile

from process_app.config import settings
from process_app.schemas.api_log_profile import LogColumnMapping
from process_app.schemas.api_logs import LogUploadResponse
from process_app.storage.file_store import JsonFileStore
from process_app.storage.paths import ensure_app_dirs


class LogService:
    def __init__(self, store: JsonFileStore | None = None) -> None:
        ensure_app_dirs()
        self.store = store or JsonFileStore(settings.data_dir / "logs_index.json")

    def save_upload(self, file: UploadFile) -> LogUploadResponse:
        log_id = uuid4().hex
        filename = Path(file.filename or "event_log.csv").name
        stored_path = settings.uploads_dir / f"{log_id}_{filename}"
        with stored_path.open("wb") as target:
            shutil.copyfileobj(file.file, target)

        metadata = _detect_metadata(stored_path)
        payload = {
            "log_id": log_id,
            "original_filename": filename,
            "stored_path": str(stored_path),
            "file_size_bytes": stored_path.stat().st_size,
            "created_at": datetime.now(UTC).isoformat(),
            **metadata,
        }
        self.store.set(log_id, payload)
        return LogUploadResponse(**payload)

    def get_log(self, log_id: str) -> LogUploadResponse | None:
        payload = self.store.get(log_id)
        return LogUploadResponse(**payload) if payload else None

    def save_column_mapping(self, log_id: str, mapping: LogColumnMapping) -> LogUploadResponse | None:
        payload = self.store.get(log_id)
        if payload is None:
            return None
        payload["column_mapping"] = mapping.model_dump(mode="json")
        self.store.set(log_id, payload)
        return LogUploadResponse(**payload)


def _detect_metadata(path: Path) -> dict:
    detected_format = path.suffix.lower().lstrip(".") or "unknown"
    if detected_format != "csv":
        return {"detected_format": detected_format, "columns": [], "row_count": None}

    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.reader(handle)
        columns = next(reader, [])
        row_count = sum(1 for _ in reader)

    return {
        "detected_format": "csv",
        "columns": columns,
        "row_count": row_count,
        "detected_case_column": _first_matching_column(columns, ["case_id", "case"]),
        "detected_activity_column": _first_matching_column(columns, ["activity", "activity_name"]),
        "detected_timestamp_column": _first_matching_column(columns, ["timestamp", "time", "event_time"]),
    }


def _first_matching_column(columns: list[str], candidates: list[str]) -> str | None:
    by_lower = {column.lower(): column for column in columns}
    for candidate in candidates:
        if candidate in by_lower:
            return by_lower[candidate]
    return None
