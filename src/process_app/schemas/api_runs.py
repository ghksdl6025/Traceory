from typing import Any, Literal

from pydantic import BaseModel, Field


RunLifecycleStatus = Literal[
    "queued", "running", "cancelling", "cancelled", "completed", "failed"
]
RunFailureCode = Literal[
    "agent_output_validation_failed",
    "provider_failed",
    "runtime_failed",
]
RunArtifactKind = Literal[
    "trace_jsonl",
    "trace_csv",
    "summary_csv",
    "visualization_png",
    "result_json",
    "other",
]


class RunArtifact(BaseModel):
    artifact_id: str
    run_id: str
    kind: RunArtifactKind
    filename: str
    relative_path: str
    content_type: str
    size_bytes: int
    created_at: str
    description: str | None = None


class RunError(BaseModel):
    error_type: str | None = None
    message: str


class RunRecord(BaseModel):
    run_id: str
    log_id: str
    question: str
    options: dict[str, Any] = Field(default_factory=dict)
    lifecycle_status: RunLifecycleStatus
    created_at: str
    started_at: str | None = None
    completed_at: str | None = None
    updated_at: str
    duration_ms: int | None = None
    error: RunError | None = None
    approval_id: str | None = None


class RunResultResponse(RunRecord):
    runtime_status: str | None = None
    inference_status: Literal[
        "generated",
        "deterministic_fallback",
        "insufficient_evidence",
    ] | None = None
    failure_code: RunFailureCode | None = None
    user_message: str | None = None
    answer: str | None = None
    requires_approval: bool = False
    has_tool_proposal: bool = False
    tool_proposal_id: str | None = None
    artifacts: list[RunArtifact] = Field(default_factory=list)


class RunEventsResponse(BaseModel):
    run_id: str
    status: str
    events: list[dict[str, Any]] = Field(default_factory=list)


class RunArtifactsResponse(BaseModel):
    run_id: str
    status: str
    artifacts: list[RunArtifact] = Field(default_factory=list)


class RunArtifactListResponse(BaseModel):
    run_id: str
    artifacts: list[RunArtifact] = Field(default_factory=list)

