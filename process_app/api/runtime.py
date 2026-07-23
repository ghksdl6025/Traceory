from fastapi import APIRouter, BackgroundTasks, HTTPException

from process_app.api.errors import error_detail
from process_app.schemas.api_runtime import RuntimeQueryRequest, RuntimeQueryResponse
from process_app.services.runtime_service import RuntimeService


router = APIRouter()


@router.post("/query", response_model=RuntimeQueryResponse)
async def query_runtime(
    request: RuntimeQueryRequest,
    background_tasks: BackgroundTasks,
) -> RuntimeQueryResponse:
    try:
        service = RuntimeService()
        return await service.submit_runtime_query(
            request,
            background_scheduler=background_tasks.add_task,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=error_detail("runtime_request_failed", str(exc))) from exc
