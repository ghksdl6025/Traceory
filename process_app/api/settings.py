from fastapi import APIRouter

from process_app.schemas.api_settings import AppSettingsResponse, AppSettingsUpdateRequest
from process_app.services.app_settings_service import AppSettingsService


router = APIRouter()


@router.get("", response_model=AppSettingsResponse)
def get_app_settings() -> AppSettingsResponse:
    return AppSettingsService().get()


@router.put("", response_model=AppSettingsResponse)
def update_app_settings(request: AppSettingsUpdateRequest) -> AppSettingsResponse:
    return AppSettingsService().update(request)
