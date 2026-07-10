from fastapi import APIRouter, HTTPException

from process_app.schemas.api_runs import RunArtifactsResponse, RunEventsResponse, RunRecord
from process_app.services.run_service import RunService


router = APIRouter()


@router.get("/{run_id}", response_model=RunRecord)
def get_run(run_id: str) -> RunRecord:
    run = RunService().get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return RunRecord.model_validate(run)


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
