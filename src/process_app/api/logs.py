from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile

from process_app.api.errors import error_detail
from process_app.schemas.api_cases import (
    CaseDetailResponse,
    CaseFilterContext,
    CaseFilterMetadataResponse,
    CaseListResponse,
    VariantComparisonResponse,
    VariantListResponse,
)
from process_app.schemas.api_log_profile import (
    LogColumnMapping,
    LogPreviewResponse,
    LogProfileResponse,
    MilestonePreviewRequest,
    MilestonePreviewResponse,
    SourceRowResponse,
)
from process_app.schemas.api_logs import LogProcessContext, LogStructureConfirmation, LogUploadResponse
from process_app.schemas.api_process_map import ProcessMapResponse
from process_app.schemas.api_process_replay import ProcessReplayResponse
from process_app.schemas.api_process_story import ProcessStory
from process_app.services.log_profile_service import LogProfileService
from process_app.services.log_service import LogService, LogUploadError
from process_app.services.process_context_service import (
    ProcessContextInferenceError,
    ProcessContextService,
)
from process_app.services.process_map_service import ProcessMapService
from process_app.services.process_replay_service import ProcessReplayService
from process_app.services.process_story_service import ProcessStoryError, ProcessStoryService


router = APIRouter()


def case_filter_context(
    filter_key: str | None = Query(default=None),
    start_time: str | None = Query(default=None),
    end_time: str | None = Query(default=None),
    variant: list[str] | None = Query(default=None),
    min_duration_seconds: float | None = Query(default=None, ge=0),
    max_duration_seconds: float | None = Query(default=None, ge=0),
    activity: str | None = Query(default=None),
    attribute_column: str | None = Query(default=None),
    attribute_value: str | None = Query(default=None),
) -> CaseFilterContext:
    return CaseFilterContext(
        preset=filter_key,
        start_time=start_time,
        end_time=end_time,
        variant=variant[0] if variant and len(variant) == 1 else None,
        variants=variant or [],
        min_duration_seconds=min_duration_seconds,
        max_duration_seconds=max_duration_seconds,
        activity=activity,
        attribute_column=attribute_column,
        attribute_value=attribute_value,
    )


@router.post("/upload", response_model=LogUploadResponse)
def upload_log(background_tasks: BackgroundTasks, file: UploadFile = File(...)) -> LogUploadResponse:
    try:
        log = LogService().save_upload(file)
        background_tasks.add_task(_precompute_process_story, log.log_id)
        return log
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


@router.get("/{log_id}/process-story", response_model=ProcessStory)
def get_log_process_story(
    log_id: str,
    ai_priority: bool = False,
    language: str = "English",
) -> ProcessStory:
    try:
        return ProcessStoryService().get_for_log(
            log_id,
            include_ai_priority=ai_priority,
            language=language,
        )
    except ProcessStoryError as error:
        raise HTTPException(
            error.status_code,
            error_detail(error.error_code, str(error)),
        ) from error


@router.post("/{log_id}/structure", response_model=LogUploadResponse)
def confirm_log_structure(
    log_id: str,
    request: LogStructureConfirmation,
    background_tasks: BackgroundTasks,
) -> LogUploadResponse:
    try:
        log = LogService().confirm_structure(log_id, request.header_mode, request.columns)
    except LogUploadError as exc:
        raise HTTPException(400, error_detail(exc.error_code, exc.message)) from exc
    if log is None:
        raise HTTPException(404, error_detail("log_not_found", "Log not found"))
    background_tasks.add_task(_precompute_process_story, log.log_id)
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


@router.get(
    "/{log_id}/source-rows/{source_row_number}", response_model=SourceRowResponse
)
def source_row(log_id: str, source_row_number: int) -> SourceRowResponse:
    try:
        row = LogProfileService().source_row(log_id, source_row_number)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail("invalid_source_row", str(exc))) from exc
    if row is None:
        raise HTTPException(
            status_code=404,
            detail=error_detail("source_row_not_found", "Source row not found"),
        )
    return row


@router.post("/{log_id}/milestone-preview", response_model=MilestonePreviewResponse)
def preview_milestones(
    log_id: str,
    request: MilestonePreviewRequest,
    limit: int = Query(default=20, ge=1, le=100),
) -> MilestonePreviewResponse:
    try:
        preview = LogProfileService().milestone_preview(log_id, request, limit)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=error_detail("invalid_milestone_mapping", str(exc)),
        ) from exc
    if preview is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return preview


@router.post("/{log_id}/milestone-conversion", response_model=LogUploadResponse)
def convert_milestones(
    log_id: str,
    request: MilestonePreviewRequest,
    background_tasks: BackgroundTasks,
) -> LogUploadResponse:
    try:
        converted = LogProfileService().confirm_milestone_conversion(log_id, request)
    except (ValueError, LogUploadError) as exc:
        raise HTTPException(
            status_code=400,
            detail=error_detail("milestone_conversion_failed", str(exc)),
        ) from exc
    if converted is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    background_tasks.add_task(_precompute_process_story, converted.log_id)
    return converted


@router.get("/{log_id}/cases", response_model=CaseListResponse)
def list_cases(
    log_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    filter_context: CaseFilterContext = Depends(case_filter_context),
) -> CaseListResponse:
    try:
        cases = LogProfileService().cases(
            log_id,
            limit=limit,
            offset=offset,
            filter_context=filter_context,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail("invalid_csv", str(exc))) from exc
    if cases is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return cases


@router.get("/{log_id}/filter-options", response_model=CaseFilterMetadataResponse)
def filter_options(
    log_id: str,
    attribute_column: str | None = Query(default=None),
    value_query: str | None = Query(default=None),
    value_limit: int = Query(default=100, ge=1, le=500),
) -> CaseFilterMetadataResponse:
    try:
        result = LogProfileService().filter_metadata(
            log_id,
            attribute_column=attribute_column,
            value_query=value_query,
            value_limit=value_limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail("invalid_filter", str(exc))) from exc
    if result is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return result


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
    filter_context: CaseFilterContext = Depends(case_filter_context),
) -> VariantListResponse:
    try:
        variants = LogProfileService().variants(
            log_id,
            limit=limit,
            offset=offset,
            filter_context=filter_context,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail("invalid_csv", str(exc))) from exc
    if variants is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return variants


@router.get("/{log_id}/variant-comparison", response_model=VariantComparisonResponse)
def compare_variants(
    log_id: str,
    left_variant: str = Query(min_length=1),
    right_variant: str = Query(min_length=1),
) -> VariantComparisonResponse:
    try:
        comparison = LogProfileService().compare_variants(log_id, left_variant, right_variant)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail("invalid_variant", str(exc))) from exc
    if comparison is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return comparison


@router.get("/{log_id}/profile", response_model=LogProfileResponse)
def profile_log(
    log_id: str,
    filter_context: CaseFilterContext = Depends(case_filter_context),
) -> LogProfileResponse:
    try:
        profile = LogProfileService().profile(log_id, filter_context=filter_context)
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
    filter_context: CaseFilterContext = Depends(case_filter_context),
) -> ProcessMapResponse:
    try:
        result = ProcessMapService().build_map(
            log_id,
            metric=metric,  # type: ignore[arg-type]
            max_nodes=max_nodes,
            max_edges=max_edges,
            filter_context=filter_context,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail("invalid_csv", str(exc))) from exc
    if result is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return result


@router.get("/{log_id}/process-replay", response_model=ProcessReplayResponse)
def process_replay(
    log_id: str,
    frame_limit: int = Query(default=180, ge=2, le=360),
    filter_context: CaseFilterContext = Depends(case_filter_context),
) -> ProcessReplayResponse:
    try:
        result = ProcessReplayService().build(
            log_id,
            frame_limit=frame_limit,
            filter_context=filter_context,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=error_detail("invalid_csv", str(exc))) from exc
    if result is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return result


@router.post("/{log_id}/column-mapping", response_model=LogUploadResponse)
def save_column_mapping(
    log_id: str,
    mapping: LogColumnMapping,
    background_tasks: BackgroundTasks,
) -> LogUploadResponse:
    try:
        log = LogProfileService().save_mapping(log_id, mapping)
    except LogUploadError as exc:
        raise HTTPException(400, error_detail(exc.error_code, exc.message)) from exc
    if log is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    background_tasks.add_task(_precompute_process_story, log.log_id)
    return log


def _precompute_process_story(log_id: str) -> None:
    """Warm deterministic Story/cache after the HTTP response has been sent."""
    try:
        ProcessStoryService().get_for_log(log_id, include_ai_priority=False)
    except (ProcessStoryError, OSError, ValueError):
        # Mapping can still be incomplete at the first upload step. A later
        # structure/mapping confirmation schedules the same cache warm-up.
        return


@router.post("/{log_id}/process-context", response_model=LogUploadResponse)
def save_process_context(log_id: str, context: LogProcessContext) -> LogUploadResponse:
    is_placeholder = context.summary.strip().lower().startswith(
        "process context has not been inferred"
    )
    log = LogService().save_process_context(
        log_id,
        context.model_copy(update={"source": "unknown" if is_placeholder else "user"}),
    )
    if log is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return log


@router.post("/{log_id}/infer-process-context", response_model=LogUploadResponse)
def infer_process_context(
    log_id: str,
    force: bool = False,
    language: str = "English",
) -> LogUploadResponse:
    try:
        log = ProcessContextService().infer(log_id, force=force, language=language)
    except ProcessContextInferenceError as exc:
        raise HTTPException(status_code=400, detail=error_detail("process_context_inference_failed", str(exc))) from exc
    if log is None:
        raise HTTPException(status_code=404, detail=error_detail("log_not_found", "Log not found"))
    return log
