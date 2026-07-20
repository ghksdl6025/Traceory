from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from process_app.api.errors import error_detail
from process_app.schemas.api_cases import (
    CaseDetailResponse,
    CaseListResponse,
    VariantListResponse,
)
from process_app.schemas.api_log_profile import (
    LogColumnMapping,
    LogPreviewResponse,
    LogProfileResponse,
)
from process_app.schemas.api_logs import LogProcessContext, LogUploadResponse
from process_app.schemas.api_process_map import ProcessMapResponse
from process_app.services.log_profile_service import LogProfileService
from process_app.services.log_service import LogService, LogUploadError
from process_app.services.process_context_service import (
    ProcessContextInferenceError,
    ProcessContextService,
)
from process_app.services.process_map_service import ProcessMapService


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


@router.get("", response_model=list[LogUploadResponse])
def list_logs(limit: int = Query(default=20, ge=1, le=100)) -> list[LogUploadResponse]:
    return LogService().list_logs(limit)


@router.get("/{log_id}", response_model=LogUploadResponse)
def get_log(log_id: str) -> LogUploadResponse:
    log = LogService().get_log(log_id)
    if log is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return log


@router.delete("/{log_id}")
def delete_log(log_id: str) -> dict[str, str]:
    if not LogService().delete_log(log_id):
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return {"status": "deleted", "log_id": log_id}


@router.get("/{log_id}/preview", response_model=LogPreviewResponse)
def preview_log(log_id: str, limit: int = Query(default=20, ge=1, le=100)) -> LogPreviewResponse:
    try:
        preview = LogProfileService().preview(log_id, limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail("invalid_csv", str(exc))) from exc
    if preview is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return preview


@router.get("/{log_id}/cases", response_model=CaseListResponse)
def list_cases(
    log_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    filter_key: str | None = Query(default=None),
) -> CaseListResponse:
    try:
        cases = LogProfileService().cases(log_id, limit=limit, offset=offset, filter_key=filter_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail("invalid_csv", str(exc))) from exc
    if cases is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return cases


@router.get("/{log_id}/cases/{case_id}", response_model=CaseDetailResponse)
def get_case(log_id: str, case_id: str) -> CaseDetailResponse:
    try:
        detail = LogProfileService().case_detail(log_id, case_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail("invalid_csv", str(exc))) from exc
    if detail is None:
        raise HTTPException(status_code=404, detail=error_detail("case_not_found", "Case not found"))
    return detail


@router.get("/{log_id}/variants", response_model=VariantListResponse)
def list_variants(
    log_id: str,
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> VariantListResponse:
    try:
        variants = LogProfileService().variants(log_id, limit=limit, offset=offset)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail("invalid_csv", str(exc))) from exc
    if variants is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return variants


@router.get("/{log_id}/profile", response_model=LogProfileResponse)
def profile_log(log_id: str) -> LogProfileResponse:
    try:
        profile = LogProfileService().profile(log_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail("invalid_csv", str(exc))) from exc
    if profile is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return profile


@router.get("/{log_id}/process-map", response_model=ProcessMapResponse)
def process_map(
    log_id: str,
    metric: str = Query(default="frequency", pattern="^(frequency|performance)$"),
    max_nodes: int = Query(default=100, ge=1, le=500),
    max_edges: int = Query(default=200, ge=1, le=1000),
    filter_key: str | None = Query(default=None),
) -> ProcessMapResponse:
    try:
        result = ProcessMapService().build_map(
            log_id,
            metric=metric,  # type: ignore[arg-type]
            max_nodes=max_nodes,
            max_edges=max_edges,
            filter_key=filter_key,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail("invalid_csv", str(exc))) from exc
    if result is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return result


@router.post("/{log_id}/column-mapping", response_model=LogUploadResponse)
def save_column_mapping(log_id: str, mapping: LogColumnMapping) -> LogUploadResponse:
    log = LogProfileService().save_mapping(log_id, mapping)
    if log is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return log


@router.post("/{log_id}/process-context", response_model=LogUploadResponse)
def save_process_context(log_id: str, context: LogProcessContext) -> LogUploadResponse:
    log = LogService().save_process_context(log_id, context)
    if log is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return log


@router.post("/{log_id}/infer-process-context", response_model=LogUploadResponse)
def infer_process_context(log_id: str) -> LogUploadResponse:
    try:
        log = ProcessContextService().infer(log_id)
    except ProcessContextInferenceError as exc:
        raise HTTPException(status_code=400, detail=error_detail("process_context_inference_failed", str(exc))) from exc
    if log is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return log
