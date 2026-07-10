from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from process_app.api.errors import error_detail
from process_app.schemas.api_log_profile import (
    LogColumnMapping,
    LogPreviewResponse,
    LogProfileResponse,
)
from process_app.schemas.api_logs import LogUploadResponse
from process_app.services.log_profile_service import LogProfileService
from process_app.services.log_service import LogService, LogUploadError


router = APIRouter()


@router.post("/upload", response_model=LogUploadResponse)
def upload_log(file: UploadFile = File(...)) -> LogUploadResponse:
    try:
        return LogService().save_upload(file)
    except LogUploadError as exc:
        raise HTTPException(
            status_code=400,
            detail=error_detail(exc.error_code, exc.message),
        ) from exc


@router.get("/{log_id}", response_model=LogUploadResponse)
def get_log(log_id: str) -> LogUploadResponse:
    log = LogService().get_log(log_id)
    if log is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return log


@router.get("/{log_id}/preview", response_model=LogPreviewResponse)
def preview_log(log_id: str, limit: int = Query(default=20, ge=1, le=100)) -> LogPreviewResponse:
    try:
        preview = LogProfileService().preview(log_id, limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail("invalid_csv", str(exc))) from exc
    if preview is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return preview


@router.get("/{log_id}/profile", response_model=LogProfileResponse)
def profile_log(log_id: str) -> LogProfileResponse:
    try:
        profile = LogProfileService().profile(log_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail("invalid_csv", str(exc))) from exc
    if profile is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return profile


@router.post("/{log_id}/column-mapping", response_model=LogUploadResponse)
def save_column_mapping(log_id: str, mapping: LogColumnMapping) -> LogUploadResponse:
    log = LogProfileService().save_mapping(log_id, mapping)
    if log is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return log
