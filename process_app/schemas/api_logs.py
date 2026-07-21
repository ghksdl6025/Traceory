from pydantic import BaseModel

from process_app.schemas.api_log_profile import LogColumnMapping


class SuggestedCaseFilter(BaseModel):
    label: str
    group: str = "AI suggested"
    description: str = ""
    include_terms: list[str] = []


class LogProcessContext(BaseModel):
    summary: str = ""
    suggested_kpis: list[str] = []
    suggested_case_filters: list[SuggestedCaseFilter] = []


class LogUploadResponse(BaseModel):
    log_id: str
    original_filename: str
    stored_path: str
    file_size_bytes: int
    created_at: str
    detected_format: str
    columns: list[str] = []
    row_count: int | None = None
    detected_case_column: str | None = None
    detected_activity_column: str | None = None
    detected_timestamp_column: str | None = None
    detected_resource_column: str | None = None
    column_mapping: LogColumnMapping | None = None
    process_context: LogProcessContext | None = None
    content_hash: str | None = None
    version: int = 1
