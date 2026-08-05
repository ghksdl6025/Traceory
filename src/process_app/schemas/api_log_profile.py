from typing import Any, Literal

from pydantic import BaseModel, Field


class LogColumnMapping(BaseModel):
    case_id_column: str | None = None
    activity_column: str | None = None
    timestamp_column: str | None = None
    resource_column: str | None = None


class LogValidationIssue(BaseModel):
    severity: Literal["info", "warning", "error"]
    code: str
    message: str
    column: str | None = None
    observed: str = ""
    impact: str = ""
    recovery_action: str = ""
    source_row_numbers: list[int] = Field(default_factory=list)


class LogInputDiagnosis(BaseModel):
    input_type: Literal["event_log", "milestone_table", "snapshot_table", "unknown"]
    readiness: Literal["ready", "needs_confirmation", "needs_conversion", "limited", "not_ready"]
    can_reconstruct_history: bool
    message: str
    candidate_case_id_column: str | None = None
    candidate_milestone_columns: list[str] = Field(default_factory=list)


class MilestonePreviewRequest(BaseModel):
    case_id_column: str | None = None
    milestone_columns: list[str] = Field(default_factory=list)
    activity_names: dict[str, str] = Field(default_factory=dict)


class MilestoneEventPreview(BaseModel):
    case_id: str
    activity: str
    timestamp: str
    source_row_number: int
    source_column: str
    attributes: dict[str, Any] = Field(default_factory=dict)


class MilestonePreviewResponse(BaseModel):
    log_id: str
    case_id_column: str
    milestone_columns: list[str]
    activity_names: dict[str, str]
    preserved_attribute_columns: list[str] = Field(default_factory=list)
    case_count: int
    event_count: int
    preview_events: list[MilestoneEventPreview] = Field(default_factory=list)
    warnings: list[LogValidationIssue] = Field(default_factory=list)


class LogPreviewResponse(BaseModel):
    log_id: str
    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    row_count: int
    preview_limit: int


class SourceRowResponse(BaseModel):
    log_id: str
    filename: str
    source_row_number: int
    values: dict[str, Any] = Field(default_factory=dict)


class DomainKpi(BaseModel):
    label: str
    value: str
    reference: str
    source: str = "backend"


class SourceFieldProfile(BaseModel):
    name: str
    data_type: Literal["empty", "boolean", "number", "datetime", "text"]
    roles: list[
        Literal["identifier", "date", "status", "amount", "description", "sensitive"]
    ] = Field(default_factory=list)
    non_null_count: int
    null_rate: float
    unique_count: int
    unique_ratio: float
    examples: list[str] = Field(default_factory=list)
    date_range: dict[str, str | None] = Field(default_factory=dict)


class SourceProfile(BaseModel):
    fields: list[SourceFieldProfile] = Field(default_factory=list)
    flags: list[Literal["empty", "reference_only", "sensitive"]] = Field(
        default_factory=list
    )


class LogProfileResponse(BaseModel):
    log_id: str
    detected_format: str
    row_count: int
    column_count: int
    columns: list[str] = Field(default_factory=list)
    detected_mapping: LogColumnMapping
    input_diagnosis: LogInputDiagnosis
    validation_issues: list[LogValidationIssue] = Field(default_factory=list)
    case_count: int | None = None
    event_count: int
    activity_count: int | None = None
    activities: list[str] = Field(default_factory=list)
    time_range: dict[str, str | None] = Field(default_factory=dict)
    top_activities: list[dict[str, Any]] = Field(default_factory=list)
    top_start_activities: list[dict[str, Any]] = Field(default_factory=list)
    top_end_activities: list[dict[str, Any]] = Field(default_factory=list)
    top_variants: list[dict[str, Any]] = Field(default_factory=list)
    average_case_duration_seconds: float | None = None
    median_case_duration_seconds: float | None = None
    simple_bottleneck_candidates: list[dict[str, Any]] = Field(default_factory=list)
    domain_kpis: list[DomainKpi] = Field(default_factory=list)
    source_profile: SourceProfile
