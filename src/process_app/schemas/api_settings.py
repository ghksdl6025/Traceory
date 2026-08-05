from typing import Literal

from pydantic import BaseModel, Field


class AppSettingsResponse(BaseModel):
    app_version: str
    ai_provider: Literal["none", "openai"]
    ai_setup_complete: bool
    ai_enabled: bool
    openai_api_key_configured: bool
    openai_model: str
    openai_model_choices: list[str]
    encryption: str


class AppSettingsUpdateRequest(BaseModel):
    ai_provider: Literal["none", "openai"] | None = None
    ai_setup_complete: bool | None = None
    openai_api_key: str | None = Field(default=None)
    openai_model: str | None = Field(default=None)
    clear_openai_api_key: bool = False


class StorageAreaStatus(BaseModel):
    name: str
    path: str
    kind: str
    size_bytes: int


class StorageStatusResponse(BaseModel):
    areas: list[StorageAreaStatus]


class StorageCleanupResponse(BaseModel):
    cleared: list[str]


class UpdateCheckResponse(BaseModel):
    current_version: str
    latest_version: str
    is_preview: bool
    update_available: bool
    release_name: str
    release_notes: str
    release_url: str
    installer_url: str | None = None
    checksum_url: str | None = None


class UpdateProgressResponse(BaseModel):
    status: str
    progress: int = 0
    version: str | None = None
    message: str | None = None
