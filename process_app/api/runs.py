from fastapi import APIRouter, HTTPException

from process_app.schemas.api_runs import RunArtifactsResponse, RunEventsResponse, RunResultResponse
from process_app.services.run_service import RunService


router = APIRouter()


@router.get("/{run_id}", response_model=RunResultResponse)
def get_run(run_id: str) -> RunResultResponse:
    result = RunService().get_run_result(run_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return result


@router.get("/{run_id}/events", response_model=RunEventsResponse)
def get_run_events(run_id: str) -> RunEventsResponse:
    run = RunService().get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return RunService().get_events(run_id)


@router.get("/{run_id}/artifacts", response_model=RunArtifactsResponse)
def get_run_artifacts(run_id: str) -> RunArtifactsResponse:
    run = RunService().get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return RunService().get_artifacts(run_id)
