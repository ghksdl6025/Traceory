from fastapi.testclient import TestClient

from process_app.config import settings
from process_app.main import create_app
from process_app.services.run_service import RunService


def configure_tmp_app(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "runs_dir", tmp_path / "runs")
    monkeypatch.setattr(settings, "artifacts_dir", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "proposal_store_path", tmp_path / "runs" / "proposals.json")
    return TestClient(create_app())


def upload_log(client: TestClient) -> str:
    response = client.post(
        "/api/logs/upload",
        files={
            "file": (
                "sample.csv",
                b"case_id,activity,timestamp\n1,A,2024-01-01T00:00:00Z\n",
                "text/csv",
            )
        },
    )
    assert response.status_code == 200
    return response.json()["log_id"]


def create_completed_run(client: TestClient, monkeypatch) -> str:
    monkeypatch.setattr(
        "process_app.services.runtime_service.run_process_intelligence_runtime",
        fake_successful_runtime,
    )
    log_id = upload_log(client)
    response = client.post(
        "/api/runtime/query",
        json={"log_id": log_id, "question": "q"},
    )
    assert response.status_code == 200
    return response.json()["run_id"]


def test_artifact_list_includes_run_files_after_run(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    run_id = create_completed_run(client, monkeypatch)

    payload = client.get(f"/api/runs/{run_id}/artifacts").json()

    filenames = {artifact["filename"] for artifact in payload["artifacts"]}
    assert {"run.json", "result.json", "events.jsonl", "artifacts.json"}.issubset(filenames)


def test_artifact_file_download_works_for_allowed_artifact_id(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    run_id = create_completed_run(client, monkeypatch)
    artifacts = client.get(f"/api/runs/{run_id}/artifacts").json()["artifacts"]
    result_artifact = next(artifact for artifact in artifacts if artifact["filename"] == "result.json")

    response = client.get(f"/api/runs/{run_id}/artifacts/{result_artifact['artifact_id']}")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["run_id"] == run_id


def test_missing_run_returns_404_for_artifacts(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)

    assert client.get("/api/runs/missing/artifacts").status_code == 404
    assert client.get("/api/runs/missing/artifacts/abc").status_code == 404
    assert client.get("/api/runs/missing/visualizations").status_code == 404


def test_missing_or_path_traversal_artifact_returns_404(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    run_id = create_completed_run(client, monkeypatch)

    assert client.get(f"/api/runs/{run_id}/artifacts/missing").status_code == 404
    assert client.get(f"/api/runs/{run_id}/artifacts/..%2Fresult.json").status_code == 404


def test_visualizations_endpoint_returns_only_png_artifacts(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    run_id = create_completed_run(client, monkeypatch)
    viz_dir = tmp_path / "runs" / run_id / "artifacts"
    viz_dir.mkdir()
    (viz_dir / "model.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (viz_dir / "model.csv").write_text("a,b\n", encoding="utf-8")

    payload = client.get(f"/api/runs/{run_id}/visualizations").json()

    assert [artifact["filename"] for artifact in payload["artifacts"]] == ["model.png"]


def test_visualization_download_returns_png(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    run_id = create_completed_run(client, monkeypatch)
    viz_dir = tmp_path / "runs" / run_id / "artifacts"
    viz_dir.mkdir()
    (viz_dir / "model.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    artifact = client.get(f"/api/runs/{run_id}/visualizations").json()["artifacts"][0]

    response = client.get(f"/api/runs/{run_id}/visualizations/{artifact['artifact_id']}")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/png")


def test_events_endpoint_still_returns_list(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    run_id = create_completed_run(client, monkeypatch)

    payload = client.get(f"/api/runs/{run_id}/events").json()

    assert isinstance(payload["events"], list)
    assert payload["events"][0]["activity"] == "Runtime started"


def test_continuation_events_appear_as_artifact(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    run_id = create_completed_run(client, monkeypatch)
    RunService().add_continuation_event(
        key="approval_id",
        value="approval-1",
        event={"type": "approval_decision", "approval_id": "approval-1"},
    )

    payload = client.get(f"/api/runs/{run_id}/artifacts").json()

    filenames = {artifact["filename"] for artifact in payload["artifacts"]}
    assert "continuation_events.jsonl" in filenames


async def fake_successful_runtime(**_kwargs):
    class Result:
        def model_dump(self, mode="json"):
            return {
                "runtime_status": "answered_without_followup",
                "final_answer": {"summary": "done"},
                "trace_id": "trace-1",
                "notes": [],
                "approval_required": True,
                "approval_request": {"approval_id": "approval-1"},
                "business_action_executed": False,
                "simulation_executed": False,
                "exported_files": {},
                "runtime_events": [{"activity": "Runtime started"}],
            }

    return Result()
