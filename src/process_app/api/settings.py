from fastapi import APIRouter

from process_app.schemas.api_settings import (
    AppSettingsResponse,
    AppSettingsUpdateRequest,
    StorageCleanupResponse,
    StorageStatusResponse,
)
from process_app.services.app_settings_service import AppSettingsService
from process_app.services.storage_maintenance_service import StorageMaintenanceService


router = APIRouter()


@router.get("", response_model=AppSettingsResponse)
def get_app_settings() -> AppSettingsResponse:
    return AppSettingsService().get()


@router.put("", response_model=AppSettingsResponse)
def update_app_settings(request: AppSettingsUpdateRequest) -> AppSettingsResponse:
    return AppSettingsService().update(request)


@router.get("/storage", response_model=StorageStatusResponse)
def get_storage_status() -> StorageStatusResponse:
    return StorageMaintenanceService().status()


@router.post("/storage/clear-caches", response_model=StorageCleanupResponse)
def clear_storage_caches() -> StorageCleanupResponse:
    return StorageMaintenanceService().clear_caches()


@router.post("/storage/clear-runtime-artifacts", response_model=StorageCleanupResponse)
def clear_runtime_artifacts() -> StorageCleanupResponse:
    return StorageMaintenanceService().clear_runtime_artifacts()
