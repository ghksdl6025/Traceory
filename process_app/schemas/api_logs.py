from pydantic import BaseModel

from process_app.schemas.api_log_profile import LogColumnMapping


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
    column_mapping: LogColumnMapping | None = None
