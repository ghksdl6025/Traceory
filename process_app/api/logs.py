from fastapi import APIRouter, File, HTTPException, UploadFile

from process_app.schemas.api_logs import LogUploadResponse
from process_app.services.log_service import LogService


router = APIRouter()


@router.post("/upload", response_model=LogUploadResponse)
def upload_log(file: UploadFile = File(...)) -> LogUploadResponse:
    return LogService().save_upload(file)


@router.get("/{log_id}", response_model=LogUploadResponse)
def get_log(log_id: str) -> LogUploadResponse:
    log = LogService().get_log(log_id)
    if log is None:
        raise HTTPException(status_code=404, detail="Log not found")
    return log
