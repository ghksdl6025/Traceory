from typing import Any

from pydantic import BaseModel, Field

from process_app.schemas.api_log_profile import LogColumnMapping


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
