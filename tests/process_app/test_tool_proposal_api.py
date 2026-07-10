from fastapi.testclient import TestClient

from process_app.config import settings
from process_app.main import create_app
from tests.factories import make_backend_proposed_analysis_tool_spec
from tool_registry.process_analysis_registry import build_process_analysis_tool_registry
from tool_registry.proposal_store import ToolProposalStore


def configure_tmp_app(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "runs_dir", tmp_path / "runs")
    monkeypatch.setattr(settings, "artifacts_dir", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "proposal_store_path", tmp_path / "runs" / "proposals.json")
    return TestClient(create_app())


def stored_proposal_id(tmp_path) -> str:
    store = ToolProposalStore(tmp_path / "runs" / "proposals.json")
    stored = store.submit_proposal(
        make_backend_proposed_analysis_tool_spec(),
        build_process_analysis_tool_registry(),
    )
    return stored.proposal_id


def test_get_missing_tool_proposal_returns_404(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)

    response = client.get("/api/tool-proposals/missing")

    assert response.status_code == 404


def test_tool_proposal_reject_or_skip_is_recorded(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    proposal_id = stored_proposal_id(tmp_path)

    rejected = client.post(
        f"/api/tool-proposals/{proposal_id}/decision",
        json={"decision": "reject", "comment": "Not enough detail"},
    ).json()
    assert rejected["status"] == "rejected"
    assert rejected["decision"] == "reject"

    proposal_id = stored_proposal_id(tmp_path)
    skipped = client.post(
        f"/api/tool-proposals/{proposal_id}/decision",
        json={"decision": "skip"},
    ).json()
    assert skipped["status"] == "needs_revision"
    assert skipped["decision"] == "skip"


def test_tool_proposal_approve_is_conservative_and_does_not_bypass_sandbox(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    proposal_id = stored_proposal_id(tmp_path)

    response = client.post(
        f"/api/tool-proposals/{proposal_id}/decision",
        json={"decision": "approve"},
    )

    payload = response.json()
    assert response.status_code == 200
    assert payload["status"] == "approved_pending_implementation"
    assert payload["decision"] == "approve"
    assert payload["generated_tool_id"] is None
    assert payload["sandbox_status"] is None
