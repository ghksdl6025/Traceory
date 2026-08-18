from pydantic import BaseModel, Field

from process_app.schemas.api_cases import CaseFilterContext


class ProcessReplayNodeState(BaseModel):
    activity: str
    event_count: int = 0


class ProcessReplayEdgeState(BaseModel):
    source: str
    target: str
    moving_count: int = 0
    waiting_count: int = 0


class ProcessReplayFrame(BaseModel):
    timestamp: str
    started_case_count: int = 0
    active_case_count: int = 0
    completed_case_count: int = 0
    completed_case_total: int = 0
    event_count: int = 0
    moving_count: int = 0
    waiting_count: int = 0
    nodes: list[ProcessReplayNodeState] = Field(default_factory=list)
    edges: list[ProcessReplayEdgeState] = Field(default_factory=list)


class ProcessReplayResponse(BaseModel):
    log_id: str
    filter_context: CaseFilterContext = Field(default_factory=CaseFilterContext)
    scope_case_count: int = 0
    replayable_case_count: int = 0
    event_count: int = 0
    timestamped_event_count: int = 0
    unplaced_event_count: int = 0
    start_timestamp: str | None = None
    end_timestamp: str | None = None
    bucket_seconds: float | None = None
    frames: list[ProcessReplayFrame] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
