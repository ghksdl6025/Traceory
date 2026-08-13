from pathlib import Path
import os
from typing import Literal

from pydantic import BaseModel, Field


def _csv_env(name: str, default: list[str]) -> list[str]:
    value = os.getenv(name)
    if not value:
        return default
    return [item.strip() for item in value.split(",") if item.strip()]


class AppSettings(BaseModel):
    app_name: str = os.getenv("PROCESS_APP_NAME", "Process Intelligence API")
    environment: Literal["local", "test", "production"] = os.getenv("PROCESS_APP_ENV", "local")
    data_dir: Path = Path("data")
    uploads_dir: Path = Path("data/uploads")
    runs_dir: Path = Path("data/runs")
    artifacts_dir: Path = Path("data/artifacts")
    conversations_dir: Path = Path("data/conversations")
    documents_dir: Path = Path("data/documents")
    document_text_cache_dir: Path = Path("data/document_text_cache")
    web_evidence_cache_dir: Path = Path("data/web_evidence_cache")
    web_evidence_cache_ttl_seconds: int = int(os.getenv("PROCESS_APP_WEB_CACHE_TTL_SECONDS", "86400"))
    runtime_single_call_timeout_seconds: int = int(os.getenv("PROCESS_APP_SINGLE_CALL_TIMEOUT_SECONDS", "30"))
    runtime_non_web_timeout_seconds: int = int(os.getenv("PROCESS_APP_RUNTIME_TIMEOUT_SECONDS", "45"))
    runtime_web_timeout_seconds: int = int(os.getenv("PROCESS_APP_WEB_RUNTIME_TIMEOUT_SECONDS", "90"))
    app_settings_path: Path = Path("data/app_settings.json")
    proposal_store_path: Path = Path("data/runs/process_intelligence_tool_proposals.json")
    max_upload_size_mb: int = int(os.getenv("PROCESS_APP_MAX_UPLOAD_SIZE_MB", "50"))
    allowed_upload_extensions: list[str] = Field(
        default_factory=lambda: _csv_env(
            "PROCESS_APP_ALLOWED_UPLOAD_EXTENSIONS",
            [".csv", ".xlsx"],
        )
    )
    cors_allow_origins: list[str] = Field(
        default_factory=lambda: _csv_env(
            "PROCESS_APP_CORS_ALLOW_ORIGINS",
            [
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "http://localhost:5175",
                "http://127.0.0.1:5175",
                "http://localhost:3000",
            ],
        )
    )
    openai_api_key: str | None = os.getenv("OPENAI_API_KEY")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-5-nano")
    openai_web_model: str = os.getenv("OPENAI_WEB_MODEL", "gpt-5.4-nano")
    openai_model_choices: list[str] = Field(
        default_factory=lambda: _csv_env(
            "OPENAI_MODEL_CHOICES",
            ["gpt-5-nano", "gpt-5.5", "gpt-5", "gpt-5-mini", "gpt-4.1", "gpt-4.1-mini"],
        )
    )


settings = AppSettings()
