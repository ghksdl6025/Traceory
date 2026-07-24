from pathlib import Path

from fastapi.testclient import TestClient

from process_app.config import settings
from process_app.main import create_app


def test_runtime_query_api_uses_runtime_service(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings, "data_dir", Path("data"))
    monkeypatch.setattr(settings, "uploads_dir", Path("data/uploads"))
    monkeypatch.setattr(settings, "runs_dir", Path("data/runs"))
    monkeypatch.setattr(settings, "artifacts_dir", Path("data/artifacts"))
    monkeypatch.setattr(settings, "conversations_dir", Path("data/conversations"))
    monkeypatch.setattr(
        settings,
        "proposal_store_path",
        Path("data/runs/process_intelligence_tool_proposals.json"),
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
        json={
            "log_id": upload["log_id"],
            "question": "is approval slow?",
            "options": {"response_language": "German"},
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["run_id"]
    assert payload["lifecycle_status"] == "completed"
    assert payload["runtime_status"] == "answered_without_followup"
    assert payload["answer"] == "Approval is within SLA."
    assert runtime_calls["event_log_path"] == (tmp_path / upload["stored_path"]).resolve()
    assert "Respond in German." in runtime_calls["user_input"]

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


def test_runtime_query_web_question_requests_web_followup(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "runs_dir", tmp_path / "runs")
    monkeypatch.setattr(settings, "artifacts_dir", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "conversations_dir", tmp_path / "conversations")
    monkeypatch.setattr(settings, "openai_api_key", None)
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
                    "runtime_status": "followup_pending",
                    "final_answer": {"summary": "Web evidence provider is not configured."},
                    "notes": [],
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
        json={
            "log_id": upload["log_id"],
            "question": "Can you find process information from web?",
        },
    )

    assert response.status_code == 200
    assert runtime_calls["force_web_followup"] is False
    assert runtime_calls["web_evidence_provider"] is None


def test_runtime_query_passes_log_and_recent_conversation_context(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "runs_dir", tmp_path / "runs")
    monkeypatch.setattr(settings, "artifacts_dir", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "conversations_dir", tmp_path / "conversations")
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
                    "final_answer": {"summary": "This log contains order handling activity."},
                    "notes": [],
                }

        return Result()

    monkeypatch.setattr(
        "process_app.services.runtime_service.run_process_intelligence_runtime",
        fake_runtime,
    )

    client = TestClient(create_app())
    upload = client.post(
        "/api/logs/upload",
        files={"file": ("sample.csv", b"case_id,activity,timestamp\n1,A,2024-01-01\n", "text/csv")},
    ).json()

    first_response = client.post(
        "/api/runtime/query",
        json={
            "log_id": upload["log_id"],
            "question": "What are the main bottlenecks?",
        },
    ).json()

    response = client.post(
        "/api/runtime/query",
        json={
            "log_id": upload["log_id"],
            "conversation_id": first_response["conversation_id"],
            "question": "I mean what is our event log about?",
        },
    )

    assert response.status_code == 200
    user_input = runtime_calls["user_input"]
    assert "Use the uploaded event log" in user_input
    assert "Uploaded log: sample.csv" in user_input
    assert "Recent conversation" in user_input
    assert "What are the main bottlenecks?" in user_input
    assert "This log contains order handling activity." in user_input
    assert "Current question: I mean what is our event log about?" in user_input
    analysis_context = runtime_calls["analysis_context"]
    assert analysis_context["dataset"]["filename"] == "sample.csv"
    assert analysis_context["prior_findings"] == ["This log contains order handling activity."]
    assert analysis_context["conversation"][-1]["text"] == "I mean what is our event log about?"

    conversation = client.get(f"/api/conversations/{first_response['conversation_id']}")
    assert conversation.status_code == 200
    assert [message["role"] for message in conversation.json()["messages"]] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]


def test_runtime_query_analyzes_the_selected_case_filter(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "runs_dir", tmp_path / "runs")
    monkeypatch.setattr(settings, "artifacts_dir", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "conversations_dir", tmp_path / "conversations")
    monkeypatch.setattr(settings, "proposal_store_path", tmp_path / "runs" / "proposals.json")
    runtime_calls = {}

    async def fake_runtime(**kwargs):
        runtime_calls.update(kwargs)

        class Result:
            def model_dump(self, mode="json"):
                return {
                    "runtime_status": "answered_without_followup",
                    "final_answer": {"summary": "Filtered case analyzed."},
                    "notes": [],
                }

        return Result()

    monkeypatch.setattr(
        "process_app.services.runtime_service.run_process_intelligence_runtime",
        fake_runtime,
    )
    client = TestClient(create_app())
    upload = client.post(
        "/api/logs/upload",
        files={"file": ("sample.csv", b"""case_id,activity,timestamp
1,Create,2024-01-01T00:00:00Z
1,Approve,2024-01-01T01:00:00Z
2,Create,2024-01-02T00:00:00Z
2,Reject,2024-01-02T01:00:00Z
""", "text/csv")},
    ).json()

    response = client.post(
        "/api/runtime/query",
        json={
            "log_id": upload["log_id"],
            "question": "What happened in this group?",
            "filter_context": {"activity": "Reject"},
        },
    )

    assert response.status_code == 200
    analysis_input = Path(runtime_calls["event_log_path"])
    assert analysis_input.name == "analysis_input.csv"
    assert "2,Reject" in analysis_input.read_text(encoding="utf-8")
    assert "1,Approve" not in analysis_input.read_text(encoding="utf-8")
    assert "Active case filter" in runtime_calls["user_input"]
