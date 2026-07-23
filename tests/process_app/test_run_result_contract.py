from pathlib import Path

from fastapi.testclient import TestClient

from process_app.config import settings
from process_app.main import create_app


def configure_tmp_app(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "runs_dir", tmp_path / "runs")
    monkeypatch.setattr(settings, "artifacts_dir", tmp_path / "artifacts")
    monkeypatch.setattr(
        settings,
        "proposal_store_path",
        tmp_path / "runs" / "process_intelligence_tool_proposals.json",
    )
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


def test_runtime_query_persists_run_result(tmp_path, monkeypatch):
    async def fake_runtime(**_kwargs):
        class Result:
            def model_dump(self, mode="json"):
                return successful_runtime_payload()

        return Result()

    monkeypatch.setattr(
        "process_app.services.runtime_service.run_process_intelligence_runtime",
        fake_runtime,
    )
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload_log(client)

    response = client.post(
        "/api/runtime/query",
        json={"log_id": log_id, "question": "is approval slow?"},
    )

    payload = response.json()
    run_dir = tmp_path / "runs" / payload["run_id"]
    assert response.status_code == 200
    assert (run_dir / "run.json").exists()
    assert (run_dir / "result.json").exists()
    assert (run_dir / "events.jsonl").exists()
    assert (run_dir / "artifacts.json").exists()
    assert payload["lifecycle_status"] == "completed"
    assert payload["runtime_status"] == "answered_without_followup"
    assert payload["duration_ms"] is not None


def test_get_run_returns_normalized_contract(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "process_app.services.runtime_service.run_process_intelligence_runtime",
        fake_successful_runtime,
    )
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload_log(client)
    run_id = client.post(
        "/api/runtime/query",
        json={"log_id": log_id, "question": "store a missing tool proposal"},
    ).json()["run_id"]

    payload = client.get(f"/api/runs/{run_id}").json()

    assert payload["run_id"] == run_id
    assert payload["log_id"] == log_id
    assert payload["question"] == "store a missing tool proposal"
    assert payload["lifecycle_status"] == "completed"
    assert payload["answer"] == "Approval is within SLA."
    assert payload["has_tool_proposal"] is True
    assert payload["tool_proposal_id"] == "proposal-1"
    assert payload["requires_approval"] is True
    assert payload["approval_id"] == "approval-1"


def test_get_run_events_returns_list(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "process_app.services.runtime_service.run_process_intelligence_runtime",
        fake_successful_runtime,
    )
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload_log(client)
    run_id = client.post(
        "/api/runtime/query",
        json={"log_id": log_id, "question": "q"},
    ).json()["run_id"]

    payload = client.get(f"/api/runs/{run_id}/events").json()

    assert payload["status"] == "available"
    assert isinstance(payload["events"], list)
    assert payload["events"][0]["activity"] == "Runtime started"


def test_get_run_artifacts_returns_list(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "process_app.services.runtime_service.run_process_intelligence_runtime",
        fake_successful_runtime,
    )
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload_log(client)
    run_id = client.post(
        "/api/runtime/query",
        json={"log_id": log_id, "question": "q"},
    ).json()["run_id"]

    payload = client.get(f"/api/runs/{run_id}/artifacts").json()

    assert payload["status"] == "available"
    filenames = {artifact["filename"] for artifact in payload["artifacts"]}
    assert {"run.json", "result.json", "events.jsonl", "artifacts.json"}.issubset(filenames)


def test_runtime_failure_is_persisted_as_failed_run(tmp_path, monkeypatch):
    async def failing_runtime(**_kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(
        "process_app.services.runtime_service.run_process_intelligence_runtime",
        failing_runtime,
    )
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload_log(client)

    response = client.post(
        "/api/runtime/query",
        json={"log_id": log_id, "question": "q"},
    )

    payload = response.json()
    run_dir = tmp_path / "runs" / payload["run_id"]
    assert response.status_code == 200
    assert payload["lifecycle_status"] == "failed"
    assert payload["error"] == {"error_type": "RuntimeError", "message": "boom"}
    assert (run_dir / "errors.json").exists()
    assert client.get(f"/api/runs/{payload['run_id']}").json()["lifecycle_status"] == "failed"


async def fake_successful_runtime(**_kwargs):
    class Result:
        def model_dump(self, mode="json"):
            return successful_runtime_payload()

    return Result()


def successful_runtime_payload() -> dict:
    return {
        "runtime_status": "answered_without_followup",
        "final_answer": {"summary": "Approval is within SLA."},
        "trace_id": "trace-1",
        "notes": [],
        "approval_required": True,
        "approval_request": {"approval_id": "approval-1"},
        "followup_result": {"metadata": {"proposal_id": "proposal-1"}},
        "business_action_executed": False,
        "simulation_executed": False,
        "exported_files": {"csv": "data/artifacts/run/runtime_events.csv"},
        "runtime_events": [{"activity": "Runtime started"}],
    }
