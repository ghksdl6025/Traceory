from fastapi import APIRouter

from process_app.services.app_settings_service import AppSettingsService


router = APIRouter()


@router.get("/health")
def health() -> dict[str, str | bool]:
    app_settings = AppSettingsService().get()
    return {
        "status": "ok",
        "service": "process-intelligence-api",
        "ai_configured": app_settings.ai_enabled,
        "ai_provider": app_settings.ai_provider,
        "ai_model": app_settings.openai_model,
    }
