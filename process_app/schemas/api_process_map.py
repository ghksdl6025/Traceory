from typing import Literal

from pydantic import BaseModel, Field

from process_app.schemas.api_log_profile import LogColumnMapping
from process_app.schemas.api_cases import CaseFilterContext


class ProcessMapNode(BaseModel):
    id: str
    label: str
    count: int
    case_count: int
    is_start: bool = False
    is_end: bool = False


class ProcessMapEdge(BaseModel):
    source: str
    target: str
    count: int
    case_count: int
    avg_waiting_seconds: float | None = None
    median_waiting_seconds: float | None = None


class ProcessMapSummary(BaseModel):
    case_count: int = 0
    event_count: int = 0
    activity_count: int = 0
    edge_count: int = 0
    start_activity_count: int = 0
    end_activity_count: int = 0


class ProcessMapResponse(BaseModel):
    log_id: str
    metric: Literal["frequency", "performance"] = "frequency"
    selected_filter_key: str | None = None
    filter_context: CaseFilterContext = Field(default_factory=CaseFilterContext)
    discovery_algorithm: str = "directly_follows_graph"
    mapping: LogColumnMapping
    nodes: list[ProcessMapNode] = Field(default_factory=list)
    edges: list[ProcessMapEdge] = Field(default_factory=list)
    summary: ProcessMapSummary = Field(default_factory=ProcessMapSummary)
    warnings: list[str] = Field(default_factory=list)
