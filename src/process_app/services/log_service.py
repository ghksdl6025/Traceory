from pathlib import Path
import csv
import hashlib
from io import BytesIO
import re
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import UploadFile
import pandas as pd

from process_app.config import settings
from process_app.schemas.api_log_profile import (
    LogColumnMapping,
    LogValidationIssue,
    MilestonePreviewRequest,
)
from process_app.schemas.api_logs import LogProcessContext, LogUploadResponse
from process_app.storage.file_store import JsonFileStore
from process_app.storage.paths import ensure_app_dirs
from tools.event_log_io import SourceStructure, detect_delimited_text_format, detect_source_structure, read_event_log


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
                and (
                    not str(payload.get("stored_path", "")).endswith("_analysis.csv.gz")
                    or int(payload.get("analysis_copy_version") or 0) >= 2
                )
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
            payload["process_context"] = same_content.get("process_context", payload["process_context"])
            if same_content.get("columns") == payload["columns"]:
                payload["column_mapping"] = same_content.get("column_mapping")
                for key in (
                    "confirmed_header_mode", "header_detected", "columns", "row_count",
                    "source_row_offset", "structure_fingerprint", "structure_confirmed_at",
                    "detected_case_column", "detected_activity_column",
                    "detected_timestamp_column", "detected_resource_column",
                ):
                    if key in same_content:
                        payload[key] = same_content[key]
        self.store.set(log_id, payload)
        return LogUploadResponse(**payload)

    def get_log(self, log_id: str) -> LogUploadResponse | None:
        payload = self._all_with_identity().get(log_id)
        return LogUploadResponse(**payload) if payload else None

    def read_frame(self, log: LogUploadResponse):
        structure = SourceStructure(
            header_mode=log.confirmed_header_mode or (
                "first_row_is_names" if log.header_detected else "all_rows_are_data"
            ),
            columns=log.columns,
            source_row_offset=log.source_row_offset,
        )
        return read_event_log(Path(log.stored_path), structure)

    def confirm_structure(self, log_id: str, header_mode: str, columns: list[str]) -> LogUploadResponse | None:
        payload = self.store.get(log_id)
        if payload is None:
            return None
        path = Path(payload["stored_path"])
        detected = detect_source_structure(path)
        expected_count = len(detected.columns)
        if header_mode == "first_row_is_names":
            raw = read_event_log(
                path,
                SourceStructure("all_rows_are_data", detected.columns, 1),
            )
            if raw.empty:
                raise LogUploadError("invalid_column_labels", "The uploaded file has no header row to confirm.")
            labels = ["" if pd.isna(value) else str(value).strip() for value in raw.iloc[0]]
        else:
            labels = [label.strip() for label in columns]
        protected = {
            "case_id", "activity", "timestamp", "source_file", "source_log_id",
            "source_row_number", "source_column", "relationship_status",
            "transformation_type",
        }
        if len(labels) != expected_count or any(not label for label in labels):
            raise LogUploadError("invalid_column_labels", "Provide one non-empty name for every visible column.")
        if len({label.casefold() for label in labels}) != len(labels):
            raise LogUploadError("invalid_column_labels", "Column names must be unique.")
        if any(label.casefold() in protected for label in labels):
            raise LogUploadError("invalid_column_labels", "Choose names that do not overwrite Traceory's protected fields.")
        offset = 2 if header_mode == "first_row_is_names" else 1
        structure = SourceStructure(header_mode, labels, offset)
        frame = read_event_log(path, structure)
        fingerprint = hashlib.sha256(
            f"{payload.get('content_hash', '')}:{header_mode}:{'|'.join(labels)}".encode()
        ).hexdigest()
        updated = dict(payload)
        updated.update(_metadata_for_columns(
            detected_format=payload.get("detected_format", path.suffix.lstrip(".")),
            columns=labels,
            row_count=len(frame),
        ))
        updated.update({
            "confirmed_header_mode": header_mode,
            "header_detected": header_mode == "first_row_is_names",
            "source_row_offset": offset,
            "structure_fingerprint": fingerprint,
            "structure_confirmed_at": datetime.now(UTC).isoformat(),
            "column_mapping": None,
        })
        self.store.set(log_id, updated)
        return LogUploadResponse(**updated)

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
        return self._replace_with_analysis_copy(generated.log_id)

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
            previous_context = payload.get("process_context") or {}
            if previous_context.get("source") in {"user", "ai"} and previous_context.get("summary"):
                payload["process_context"] = previous_context
            else:
                payload["process_context"] = {
                    **_guess_process_context(
                        payload.get("original_filename", "event_log.csv"),
                        payload.get("columns", []),
                        [],
                    ),
                    "process_name": previous_context.get("process_name", ""),
                    "case_label": previous_context.get("case_label", ""),
                }
        payload["column_mapping"] = serialized_mapping
        self.store.set(log_id, payload)
        return self._replace_with_analysis_copy(log_id)

    def _replace_with_analysis_copy(self, log_id: str) -> LogUploadResponse:
        payload = self.store.get(log_id)
        if payload is None:
            raise LogUploadError("log_not_found", "Log not found.")
        current = LogUploadResponse(**payload)
        mapping = current.column_mapping
        required = [mapping.case_id_column, mapping.activity_column, mapping.timestamp_column] if mapping else []
        if not mapping or any(not column for column in required):
            raise LogUploadError("incomplete_mapping", "Confirm the item, activity, and timestamp columns first.")
        if (
            current.stored_path.endswith("_analysis.csv.gz")
            and mapping.case_id_column == "case_id"
            and mapping.activity_column == "activity"
            and mapping.timestamp_column == "timestamp"
            and mapping.resource_column in {None, "resource"}
        ):
            return current

        frame = self.read_frame(current)
        missing = [column for column in [*required, mapping.resource_column] if column and column not in frame.columns]
        if missing:
            raise LogUploadError("invalid_mapping", f"Mapped columns are missing: {', '.join(missing)}")

        source_columns = {
            "case_id": mapping.case_id_column,
            "activity": mapping.activity_column,
            "timestamp": mapping.timestamp_column,
            "resource": mapping.resource_column,
        }
        analysis = pd.DataFrame({
            output: frame[source]
            for output, source in source_columns.items()
            if source
        })
        analysis["source_file"] = frame["source_file"] if "source_file" in frame else current.original_filename
        analysis["source_row_number"] = (
            frame["source_row_number"]
            if "source_row_number" in frame
            else range(current.source_row_offset, current.source_row_offset + len(frame))
        )
        used = {str(column).casefold() for column in analysis.columns}
        selected = {column for column in source_columns.values() if column}
        selected.update({"source_file", "source_row_number"})
        for column in frame.columns:
            if column in selected:
                continue
            target = str(column)
            while target.casefold() in used:
                target = f"source_{target}"
            analysis[target] = frame[column]
            used.add(target.casefold())

        old_path = Path(current.stored_path)
        stem = re.sub(r"(?i)\.(csv|xlsx)(\.gz)?$", "", current.original_filename)
        final_path = settings.uploads_dir / f"{log_id}_{stem}_analysis.csv.gz"
        temporary = final_path.with_suffix(".tmp.gz")
        analysis.to_csv(temporary, index=False, compression="gzip")
        verified = pd.read_csv(
            temporary,
            compression="gzip",
            keep_default_na=False,
            na_values=[""],
        )
        if len(verified) != len(analysis) or list(verified.columns) != list(analysis.columns):
            temporary.unlink(missing_ok=True)
            raise LogUploadError("analysis_copy_failed", "The normalized analysis log could not be verified.")
        temporary.replace(final_path)

        canonical_mapping = LogColumnMapping(
            case_id_column="case_id",
            activity_column="activity",
            timestamp_column="timestamp",
            resource_column="resource" if mapping.resource_column else None,
        )
        provenance = [
            {
                "output_name": output,
                "source_filename": current.original_filename,
                "source_column": source,
            }
            for output, source in source_columns.items()
            if source
        ]
        updated = dict(payload)
        updated.update({
            "stored_path": str(final_path),
            "file_size_bytes": final_path.stat().st_size,
            "detected_format": "csv",
            "csv_delimiter": ",",
            "text_encoding": "utf-8",
            "header_detected": True,
            "confirmed_header_mode": "first_row_is_names",
            "columns": list(analysis.columns),
            "row_count": len(analysis),
            "detected_case_column": "case_id",
            "detected_activity_column": "activity",
            "detected_timestamp_column": "timestamp",
            "detected_resource_column": "resource" if mapping.resource_column else None,
            "column_mapping": canonical_mapping.model_dump(mode="json"),
            "attribute_provenance": [*payload.get("attribute_provenance", []), *provenance],
            "analysis_copy_version": 2,
        })
        previous_context = updated.get("process_context") or {}
        if previous_context.get("source") not in {"user", "ai"}:
            activities = analysis["activity"].dropna().astype(str).value_counts().index.tolist()
            updated["process_context"] = {
                **_guess_process_context(current.original_filename, list(analysis.columns), activities),
                "process_name": previous_context.get("process_name", ""),
                "case_label": previous_context.get("case_label", ""),
            }
        self.store.set(log_id, updated)
        if old_path != final_path:
            old_path.unlink(missing_ok=True)
        return LogUploadResponse(**updated)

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
            if not payload.get("detected_case_column"):
                detected_case_column = detect_case_column(payload.get("columns", []))
                if detected_case_column:
                    payload["detected_case_column"] = detected_case_column
                    changed = True
            if not payload.get("detected_resource_column"):
                detected_resource_column = detect_resource_column(payload.get("columns", []))
                if detected_resource_column:
                    payload["detected_resource_column"] = detected_resource_column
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
            structure = detect_source_structure(path)
            frame = read_event_log(path, structure)
        except Exception:
            return {"detected_format": "xlsx", "columns": [], "row_count": None}
        return _metadata_for_columns(
            detected_format="xlsx",
            columns=[str(column) for column in frame.columns],
            row_count=len(frame),
        ) | {"header_detected": structure.header_mode == "first_row_is_names", "source_row_offset": structure.source_row_offset}

    try:
        text_format = detect_delimited_text_format(path)
        structure = detect_source_structure(path)
        with path.open(newline="", encoding=text_format.encoding) as handle:
            reader = csv.reader(handle, delimiter=text_format.delimiter)
            first_row = next(reader, [])
            columns = structure.columns
            row_count = sum(1 for _ in reader) + (0 if structure.header_mode == "first_row_is_names" else bool(first_row))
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
        header_detected=structure.header_mode == "first_row_is_names",
        source_row_offset=structure.source_row_offset,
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
        "detected_case_column": detect_case_column(columns),
        "detected_activity_column": _first_matching_column(
            columns,
            ["activity", "activity_name", "activity name", "concept:name", "task"],
        ),
        "detected_timestamp_column": _first_matching_column(
            columns,
            ["timestamp", "complete timestamp", "completetime", "time:timestamp", "event_time", "time"],
        ),
        "detected_resource_column": detect_resource_column(columns),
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


def detect_case_column(columns: list[str]) -> str | None:
    detected = _first_matching_column(
        columns,
        [
            "case_id", "case id", "case:concept:name", "case",
            "order_id", "ticket_id", "work_order_id", "job_id", "request_id",
            "transaction_id", "incident_id", "appointment_id", "repair_id",
            "booking_id", "application_id", "claim_id", "delivery_id", "id",
        ],
    )
    if detected:
        return detected
    id_columns = [column for column in columns if re.search(r"(?:^|[_\s-])id$", column.strip(), re.I)]
    return id_columns[0] if len(id_columns) == 1 else None


def detect_resource_column(columns: list[str]) -> str | None:
    return _first_matching_column(
        columns,
        ["resource", "org:resource", "org:group", "org:role", "user", "assignee", "owner", "employee", "staff", "barista", "server"],
    )


def _column_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _guess_process_context(filename: str, columns: list[str], activities: list[str]) -> dict:
    labels = [" ".join(str(value).split()) for value in activities if str(value).strip()]
    if labels:
        shown = ", ".join(labels[:5])
        return {
            "summary": (
                f"This file records work across {len(labels)} observed activities, including {shown}. "
                "The description is based on recorded activity labels and can be corrected."
            ),
            "source": "unknown",
            "suggested_kpis": [],
        }
    return {
        "summary": "Process context has not been inferred yet. Ask AI to inspect the activity names, or describe the process manually.",
        "source": "unknown",
        "suggested_kpis": [],
    }
