from typing import Any

from pydantic import BaseModel, Field


class RuntimeQueryRequest(BaseModel):
    log_id: str
    question: str = Field(min_length=1)
    options: dict[str, Any] = Field(default_factory=dict)


class RuntimeQueryResponse(BaseModel):
    run_id: str
    status: str
    answer: str | None = None
    runtime_status: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)
