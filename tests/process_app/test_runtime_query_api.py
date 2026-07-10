from pathlib import Path

from fastapi.testclient import TestClient

from process_app.config import settings
from process_app.main import create_app


def test_runtime_query_api_uses_runtime_service(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "runs_dir", tmp_path / "runs")
    monkeypatch.setattr(settings, "artifacts_dir", tmp_path / "artifacts")
    monkeypatch.setattr(
        settings,
        "proposal_store_path",
        tmp_path / "runs" / "process_intelligence_tool_proposals.json",
    )

    runtime_calls = {}

    async def fake_runtime(**kwargs):
        runtime_calls.update(kwargs)

        class Result:
            def model_dump(self, mode="json"):
                return {
                    "runtime_status": "answered_without_followup",
                    "final_answer": {"summary": "Approval is within SLA."},
                    "trace_id": "trace-1",
                    "notes": [],
                    "business_action_executed": False,
                    "simulation_executed": False,
                    "exported_files": {"csv": "data/artifacts/run/runtime_events.csv"},
                    "runtime_events": [{"activity": "Runtime started"}],
                }

        return Result()

    monkeypatch.setattr(
        "process_app.services.runtime_service.run_process_intelligence_runtime",
        fake_runtime,
    )

    client = TestClient(create_app())
    upload = client.post(
        "/api/logs/upload",
        files={"file": ("sample.csv", b"case_id,activity\n1,A\n", "text/csv")},
    ).json()

    response = client.post(
        "/api/runtime/query",
        json={"log_id": upload["log_id"], "question": "is approval slow?"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["run_id"]
    assert payload["lifecycle_status"] == "completed"
    assert payload["runtime_status"] == "answered_without_followup"
    assert payload["answer"] == "Approval is within SLA."
    assert runtime_calls["event_log_path"] == tmp_path / "uploads" / Path(upload["stored_path"]).name

    run_response = client.get(f"/api/runs/{payload['run_id']}")
    assert run_response.status_code == 200
    assert run_response.json()["lifecycle_status"] == "completed"
    assert run_response.json()["answer"] == "Approval is within SLA."

    events_response = client.get(f"/api/runs/{payload['run_id']}/events")
    assert events_response.status_code == 200
    assert events_response.json()["events"][0]["activity"] == "Runtime started"

    artifacts_response = client.get(f"/api/runs/{payload['run_id']}/artifacts")
    assert artifacts_response.status_code == 200
    filenames = {artifact["filename"] for artifact in artifacts_response.json()["artifacts"]}
    assert {"run.json", "result.json", "events.jsonl", "artifacts.json"}.issubset(filenames)
