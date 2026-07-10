from fastapi import APIRouter, HTTPException

from process_app.schemas.api_runtime import RuntimeQueryRequest, RuntimeQueryResponse
from process_app.services.runtime_service import RuntimeService


router = APIRouter()


@router.post("/query", response_model=RuntimeQueryResponse)
async def query_runtime(request: RuntimeQueryRequest) -> RuntimeQueryResponse:
    try:
        return await RuntimeService().run_query(request)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
