from fastapi import APIRouter, HTTPException

from process_app.api.errors import error_detail
from process_app.schemas.api_runtime import RuntimeQueryRequest, RuntimeQueryResponse
from process_app.services.runtime_service import RuntimeService
from process_app.services.run_cancellation import schedule_run_task


router = APIRouter()


@router.post("/query", response_model=RuntimeQueryResponse)
async def query_runtime(
    request: RuntimeQueryRequest,
) -> RuntimeQueryResponse:
    try:
        service = RuntimeService()
        return await service.submit_runtime_query(
            request,
            background_scheduler=lambda function, run_id, run_request: schedule_run_task(
                run_id,
                function(run_id, run_request),
            ),
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=error_detail("runtime_request_failed", str(exc))) from exc
