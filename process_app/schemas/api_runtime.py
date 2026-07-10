from typing import Any

from pydantic import BaseModel, Field


class RuntimeQueryRequest(BaseModel):
    log_id: str
    question: str = Field(min_length=1)
    options: dict[str, Any] = Field(default_factory=dict)


class RuntimeQueryResponse(BaseModel):
    run_id: str
    log_id: str | None = None
    question: str | None = None
    status: str
    lifecycle_status: str | None = None
    answer: str | None = None
    runtime_status: str | None = None
    created_at: str | None = None
    started_at: str | None = None
    completed_at: str | None = None
    duration_ms: int | None = None
    requires_approval: bool = False
    has_tool_proposal: bool = False
    approval_id: str | None = None
    tool_proposal_id: str | None = None
    artifacts: list[dict[str, str]] = Field(default_factory=list)
    error: dict[str, Any] | None = None
    raw: dict[str, Any] = Field(default_factory=dict)
