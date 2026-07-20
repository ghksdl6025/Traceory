from typing import Literal

from pydantic import BaseModel, Field


class ConversationMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str
    created_at: str
    run_id: str | None = None
    status: str | None = None


class ConversationResponse(BaseModel):
    conversation_id: str
    messages: list[ConversationMessage] = Field(default_factory=list)
