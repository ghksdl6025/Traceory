from typing import Any

from pydantic import BaseModel, Field


class RunRecord(BaseModel):
    run_id: str
    log_id: str
    question: str
    options: dict[str, Any] = Field(default_factory=dict)
    status: str
    created_at: str
    updated_at: str
    result: dict[str, Any] | None = None
    error: str | None = None


class RunEventsResponse(BaseModel):
    run_id: str
    status: str
    events: list[dict[str, Any]] = Field(default_factory=list)


class RunArtifactsResponse(BaseModel):
    run_id: str
    status: str
    artifacts: dict[str, str] = Field(default_factory=dict)
