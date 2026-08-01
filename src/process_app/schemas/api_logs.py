from typing import Literal

from pydantic import BaseModel, Field

from process_app.schemas.api_log_profile import (
    LogColumnMapping,
    LogValidationIssue,
    MilestonePreviewRequest,
)


class SuggestedCaseFilter(BaseModel):
    label: str
    group: str = "AI suggested"
    description: str = ""
    include_terms: list[str] = Field(default_factory=list)
    match: Literal["any", "all"] = "any"


class SuggestedKpiDefinition(BaseModel):
    label: str
    calculation: Literal["case_share", "average_case_duration", "average_time_between"]
    include_activities: list[str] = Field(default_factory=list)
    match: Literal["any", "all"] = "any"
    from_activity: str | None = None
    to_activity: str | None = None
    description: str = ""


class LogProcessContext(BaseModel):
    summary: str = ""
    language: Literal["English", "German"] | None = None
    source: Literal["ai", "user", "unknown"] = "unknown"
    suggested_kpis: list[str] = Field(default_factory=list)
    suggested_kpi_definitions: list[SuggestedKpiDefinition] = Field(default_factory=list)
    suggested_case_filters: list[SuggestedCaseFilter] = Field(default_factory=list)


class LogUploadResponse(BaseModel):
    log_id: str
    original_filename: str
    stored_path: str
    file_size_bytes: int
    created_at: str
    detected_format: str
    csv_delimiter: str | None = None
    text_encoding: str | None = None
    header_detected: bool | None = None
    columns: list[str] = Field(default_factory=list)
    row_count: int | None = None
    detected_case_column: str | None = None
    detected_activity_column: str | None = None
    detected_timestamp_column: str | None = None
    detected_resource_column: str | None = None
    column_mapping: LogColumnMapping | None = None
    process_context: LogProcessContext | None = None
    content_hash: str | None = None
    version: int = 1
    source_log_id: str | None = None
    transformation_type: Literal["milestone_to_event_log", "journey_event_log"] | None = None
    milestone_mapping: MilestonePreviewRequest | None = None
    transformation_warnings: list[LogValidationIssue] = Field(default_factory=list)
