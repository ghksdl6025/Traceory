from typing import Any

from pydantic import BaseModel, Field

from process_app.schemas.api_log_profile import LogColumnMapping


class CaseFilterContext(BaseModel):
    preset: str | None = None
    start_time: str | None = None
    end_time: str | None = None
    variant: str | None = None
    variants: list[str] = Field(default_factory=list)
    min_duration_seconds: float | None = Field(default=None, ge=0)
    max_duration_seconds: float | None = Field(default=None, ge=0)
    activity: str | None = None
    attribute_column: str | None = None
    attribute_value: str | None = None


class CaseSummary(BaseModel):
    case_id: str
    event_count: int
    start_timestamp: str | None = None
    end_timestamp: str | None = None
    duration_seconds: float | None = None
    variant: str


class CaseEvent(BaseModel):
    activity: str
    timestamp: str | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)


class CaseListResponse(BaseModel):
    log_id: str
    total_cases: int
    filtered_cases: int
    limit: int
    offset: int
    selected_filter_key: str | None = None
    filter_context: CaseFilterContext = Field(default_factory=CaseFilterContext)
    mapping: LogColumnMapping
    available_filters: list["CaseFilterOption"] = Field(default_factory=list)
    cases: list[CaseSummary] = Field(default_factory=list)


class CaseFilterOption(BaseModel):
    key: str
    label: str
    group: str
    description: str
    case_count: int
    source: str
    reference: str | None = None


class CaseFilterValueOption(BaseModel):
    value: str
    case_count: int


class CaseFilterMetadataResponse(BaseModel):
    log_id: str
    time_start: str | None = None
    time_end: str | None = None
    duration_min_seconds: float | None = None
    duration_max_seconds: float | None = None
    duration_p50_seconds: float | None = None
    duration_p80_seconds: float | None = None
    duration_p95_seconds: float | None = None
    activities: list[CaseFilterValueOption] = Field(default_factory=list)
    variants: list[CaseFilterValueOption] = Field(default_factory=list)
    attribute_columns: list[str] = Field(default_factory=list)
    selected_attribute: str | None = None
    attribute_values: list[CaseFilterValueOption] = Field(default_factory=list)


class CaseDetailResponse(BaseModel):
    log_id: str
    case_id: str
    event_count: int
    start_timestamp: str | None = None
    end_timestamp: str | None = None
    duration_seconds: float | None = None
    variant: str
    events: list[CaseEvent] = Field(default_factory=list)


class VariantSummary(BaseModel):
    variant_id: str
    activity_sequence: list[str] = Field(default_factory=list)
    case_count: int
    percentage: float
    average_duration_seconds: float | None = None


class VariantListResponse(BaseModel):
    log_id: str
    total_variants: int
    total_cases: int
    limit: int
    offset: int
    variants: list[VariantSummary] = Field(default_factory=list)


class VariantComparisonSide(BaseModel):
    variant: str
    activity_sequence: list[str]
    case_count: int
    percentage: float
    average_duration_seconds: float | None = None
    median_duration_seconds: float | None = None


class VariantComparisonResponse(BaseModel):
    log_id: str
    left: VariantComparisonSide
    right: VariantComparisonSide
    common_activities: list[str] = Field(default_factory=list)
    left_only_activities: list[str] = Field(default_factory=list)
    right_only_activities: list[str] = Field(default_factory=list)
    common_transitions: list[str] = Field(default_factory=list)
    left_only_transitions: list[str] = Field(default_factory=list)
    right_only_transitions: list[str] = Field(default_factory=list)
    average_duration_difference_seconds: float | None = None
