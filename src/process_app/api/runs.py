from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from process_app.api.errors import error_detail
from process_app.schemas.api_runs import (
    RunArtifactListResponse,
    RunArtifactsResponse,
    RunEventsResponse,
    RunResultResponse,
)
from process_app.services.artifact_service import ArtifactService
from process_app.services.run_service import RunService
from process_app.services.run_cancellation import cancel_run_task


router = APIRouter()


@router.get("", response_model=list[RunResultResponse])
def list_runs() -> list[RunResultResponse]:
    return RunService().list_runs()


@router.get("/{run_id}", response_model=RunResultResponse)
def get_run(run_id: str) -> RunResultResponse:
    result = RunService().get_run_result(run_id)
    if result is None:
        raise HTTPException(status_code=404, detail=error_detail("run_not_found", "Run not found"))
    return result


@router.post("/{run_id}/cancel", response_model=RunResultResponse)
async def cancel_run(run_id: str) -> RunResultResponse:
    service = RunService()
    if service.get_run(run_id) is None:
        raise HTTPException(status_code=404, detail=error_detail("run_not_found", "Run not found"))
    result = service.request_cancel(run_id)
    if result.lifecycle_status == "cancelling":
        if cancel_run_task(run_id):
            return service.get_run_result(run_id) or result
        return service.cancel_run(run_id)
    return result


@router.get("/{run_id}/events", response_model=RunEventsResponse)
def get_run_events(run_id: str) -> RunEventsResponse:
    run = RunService().get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=error_detail("run_not_found", "Run not found"))
    return RunService().list_run_events(run_id)


@router.get("/{run_id}/artifacts", response_model=RunArtifactsResponse)
def get_run_artifacts(run_id: str) -> RunArtifactsResponse:
    listing = ArtifactService().list_artifacts(run_id)
    if listing is None:
        raise HTTPException(status_code=404, detail=error_detail("run_not_found", "Run not found"))
    return RunArtifactsResponse(
        run_id=run_id,
        status="available" if listing.artifacts else "empty",
        artifacts=listing.artifacts,
    )


@router.get("/{run_id}/artifacts/{artifact_id}")
def download_run_artifact(run_id: str, artifact_id: str) -> FileResponse:
    resolved = ArtifactService().resolve_artifact(run_id, artifact_id)
    if resolved is None:
        raise HTTPException(status_code=404, detail=error_detail("artifact_not_found", "Artifact not found"))
    path, artifact = resolved
    return FileResponse(path, media_type=artifact.content_type, filename=artifact.filename)


@router.get("/{run_id}/visualizations", response_model=RunArtifactListResponse)
def get_run_visualizations(run_id: str) -> RunArtifactListResponse:
    listing = ArtifactService().list_visualizations(run_id)
    if listing is None:
        raise HTTPException(status_code=404, detail=error_detail("run_not_found", "Run not found"))
    return listing


@router.get("/{run_id}/visualizations/{visualization_id}")
def download_run_visualization(run_id: str, visualization_id: str) -> FileResponse:
    resolved = ArtifactService().resolve_artifact(run_id, visualization_id)
    if resolved is None or resolved[1].kind != "visualization_png":
        raise HTTPException(status_code=404, detail=error_detail("visualization_not_found", "Visualization not found"))
    path, artifact = resolved
    return FileResponse(path, media_type="image/png", filename=artifact.filename)
