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


class LogPreviewResponse(BaseModel):
    log_id: str
    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    row_count: int
    preview_limit: int


class DomainKpi(BaseModel):
    label: str
    value: str
    reference: str
    source: str = "backend"


class LogProfileResponse(BaseModel):
    log_id: str
    detected_format: str
    row_count: int
    column_count: int
    columns: list[str] = Field(default_factory=list)
    detected_mapping: LogColumnMapping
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
