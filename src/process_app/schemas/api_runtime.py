from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from process_app.schemas.api_runs import RunArtifact, RunFailureCode
from process_app.schemas.api_cases import CaseFilterContext


class RuntimeQueryOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    web_evidence_mode: Literal["disabled", "auto", "required"] = "auto"
    response_language: Literal["English", "German"] | None = None
    journey_id: str | None = None
    story_revision: str | None = None
    story_projection: Literal["base", "ai_priority"] | None = None
    active_stage_id: str | None = None
    active_finding_id: str | None = None
    active_case_id: str | None = None


class RuntimeQueryRequest(BaseModel):
    log_id: str
    question: str = Field(min_length=1)
    execution_mode: Literal["sync", "background"] = "sync"
    conversation_id: str | None = None
    filter_context: CaseFilterContext = Field(default_factory=CaseFilterContext)
    options: RuntimeQueryOptions = Field(default_factory=RuntimeQueryOptions)


class RuntimeQueryResponse(BaseModel):
    run_id: str
    log_id: str | None = None
    question: str | None = None
    status: str
    lifecycle_status: str | None = None
    answer: str | None = None
    runtime_status: str | None = None
    inference_status: Literal[
        "generated",
        "deterministic_fallback",
        "insufficient_evidence",
    ] | None = None
    failure_code: RunFailureCode | None = None
    user_message: str | None = None
    created_at: str | None = None
    started_at: str | None = None
    completed_at: str | None = None
    duration_ms: int | None = None
    requires_approval: bool = False
    has_tool_proposal: bool = False
    approval_id: str | None = None
    tool_proposal_id: str | None = None
    artifacts: list[RunArtifact] = Field(default_factory=list)
    error: dict[str, Any] | None = None
    polling_url: str | None = None
    run_url: str | None = None
    conversation_id: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)
