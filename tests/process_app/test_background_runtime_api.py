from fastapi.testclient import TestClient

from process_app.config import settings
from process_app.main import create_app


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


def test_runtime_query_background_returns_run_id_without_waiting(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "process_app.services.runtime_service.run_process_intelligence_runtime",
        fake_successful_runtime,
    )
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload_log(client)

    response = client.post(
        "/api/runtime/query",
        json={
            "log_id": log_id,
            "question": "is approval slow?",
            "execution_mode": "background",
        },
    )

    payload = response.json()
    assert response.status_code == 200
    assert payload["run_id"]
    assert payload["lifecycle_status"] == "queued"
    assert payload["runtime_status"] is None
    assert payload["answer"] is None
    assert payload["polling_url"] == f"/api/runs/{payload['run_id']}"


def test_background_execution_marks_run_completed(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "process_app.services.runtime_service.run_process_intelligence_runtime",
        fake_successful_runtime,
    )
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload_log(client)
    run_id = client.post(
        "/api/runtime/query",
        json={"log_id": log_id, "question": "q", "execution_mode": "background"},
    ).json()["run_id"]

    payload = client.get(f"/api/runs/{run_id}").json()

    assert payload["lifecycle_status"] == "completed"
    assert payload["answer"] == "done"


def test_background_execution_failure_marks_run_failed(tmp_path, monkeypatch):
    async def failing_runtime(**_kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(
        "process_app.services.runtime_service.run_process_intelligence_runtime",
        failing_runtime,
    )
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload_log(client)
    run_id = client.post(
        "/api/runtime/query",
        json={"log_id": log_id, "question": "q", "execution_mode": "background"},
    ).json()["run_id"]

    payload = client.get(f"/api/runs/{run_id}").json()

    assert payload["lifecycle_status"] == "failed"
    assert payload["error"] == {"error_type": "RuntimeError", "message": "boom"}


def test_sync_execution_still_returns_completed_result(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "process_app.services.runtime_service.run_process_intelligence_runtime",
        fake_successful_runtime,
    )
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload_log(client)

    response = client.post(
        "/api/runtime/query",
        json={"log_id": log_id, "question": "q"},
    )

    payload = response.json()
    assert response.status_code == 200
    assert payload["lifecycle_status"] == "completed"
    assert payload["runtime_status"] == "answered_without_followup"
    assert payload["answer"] == "done"


def test_get_run_can_poll_lifecycle_status(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "process_app.services.runtime_service.run_process_intelligence_runtime",
        fake_successful_runtime,
    )
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload_log(client)
    run_id = client.post(
        "/api/runtime/query",
        json={"log_id": log_id, "question": "q", "execution_mode": "background"},
    ).json()["run_id"]

    payload = client.get(f"/api/runs/{run_id}").json()

    assert payload["run_id"] == run_id
    assert payload["lifecycle_status"] in {"queued", "running", "completed", "failed"}


async def fake_successful_runtime(**_kwargs):
    class Result:
        def model_dump(self, mode="json"):
            return {
                "runtime_status": "answered_without_followup",
                "final_answer": {"summary": "done"},
                "trace_id": "trace-1",
                "notes": [],
                "approval_required": False,
                "business_action_executed": False,
                "simulation_executed": False,
                "exported_files": {},
                "runtime_events": [],
            }

    return Result()
