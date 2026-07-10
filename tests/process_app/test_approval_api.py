from fastapi.testclient import TestClient

from process_app.config import settings
from process_app.main import create_app


class FakeApproval:
    status = "pending"

    def model_dump(self, mode="json"):
        return {"approval_id": "approval-1", "status": self.status}


def configure_tmp_app(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "runs_dir", tmp_path / "runs")
    monkeypatch.setattr(settings, "artifacts_dir", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "proposal_store_path", tmp_path / "runs" / "proposals.json")
    return TestClient(create_app())


def test_get_missing_approval_returns_404(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)

    response = client.get("/api/approvals/missing")

    assert response.status_code == 404


def test_approval_reject_records_decision_without_execution(tmp_path, monkeypatch):
    calls = {"simulated": False}

    def fake_record(approval_id, approved, reason):
        assert approval_id == "approval-1"
        assert approved is False
        return {"approval_id": approval_id, "status": "rejected", "decision_reason": reason}

    monkeypatch.setattr("process_app.services.approval_service.record_approval_decision_by_id", fake_record)
    monkeypatch.setattr(
        "process_app.services.approval_service.simulate_action_execution_by_approval_id",
        lambda _approval_id: calls.update(simulated=True),
    )
    client = configure_tmp_app(tmp_path, monkeypatch)

    response = client.post(
        "/api/approvals/approval-1/decision",
        json={"decision": "reject", "comment": "No thanks"},
    )

    payload = response.json()
    assert response.status_code == 200
    assert payload["status"] == "rejected"
    assert payload["decision"] == "reject"
    assert payload["simulation_only"] is True
    assert payload["business_action_executed"] is False
    assert payload["production_executed"] is False
    assert payload["action_execution_result"] is None
    assert calls["simulated"] is False


def test_approval_approve_simulates_only(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "process_app.services.approval_service.record_approval_decision_by_id",
        lambda approval_id, approved, reason: {"approval_id": approval_id, "status": "approved"},
    )
    monkeypatch.setattr(
        "process_app.services.approval_service.simulate_action_execution_by_approval_id",
        lambda approval_id: {
            "approval_id": approval_id,
            "status": "simulated_completed",
            "real_execution_performed": False,
        },
    )
    client = configure_tmp_app(tmp_path, monkeypatch)

    response = client.post(
        "/api/approvals/approval-1/decision",
        json={"decision": "approve"},
    )

    payload = response.json()
    assert response.status_code == 200
    assert payload["status"] == "approved"
    assert payload["decision"] == "approve"
    assert payload["action_execution_result"]["status"] == "simulated_completed"
    assert payload["business_action_executed"] is False
    assert payload["production_executed"] is False
