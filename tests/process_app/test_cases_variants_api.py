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


def upload(client: TestClient, content: bytes) -> str:
    response = client.post(
        "/api/logs/upload",
        files={"file": ("sample.csv", content, "text/csv")},
    )
    assert response.status_code == 200
    return response.json()["log_id"]


def standard_csv() -> bytes:
    return b"""case_id,activity,timestamp,resource
1,Create,2024-01-01T00:00:00Z,u1
1,Approve,2024-01-01T01:00:00Z,u2
1,Ship,2024-01-01T03:00:00Z,u3
2,Create,2024-01-02T00:00:00Z,u1
2,Approve,2024-01-02T02:00:00Z,u2
2,Review,2024-01-02T04:00:00Z,u4
2,Ship,2024-01-02T05:00:00Z,u3
"""


def test_case_list_returns_paginated_summaries(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    payload = client.get(f"/api/logs/{log_id}/cases?limit=1").json()

    assert payload["total_cases"] == 2
    assert payload["filtered_cases"] == 2
    assert payload["available_filters"]
    assert payload["limit"] == 1
    assert len(payload["cases"]) == 1
    assert payload["cases"][0]["case_id"] == "1"
    assert payload["cases"][0]["event_count"] == 3
    assert payload["cases"][0]["variant"] == "Create -> Approve -> Ship"


def test_case_list_can_filter_in_backend(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    payload = client.get(f"/api/logs/{log_id}/cases?filter_key=path_risk").json()
    assert payload["filtered_cases"] == 0

    payload = client.get(f"/api/logs/{log_id}/cases?filter_key=performance_slow").json()
    assert payload["selected_filter_key"] == "performance_slow"
    assert payload["filtered_cases"] == 1
    assert payload["cases"][0]["case_id"] == "2"


def test_case_detail_returns_ordered_events(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    payload = client.get(f"/api/logs/{log_id}/cases/2").json()

    assert payload["case_id"] == "2"
    assert payload["event_count"] == 4
    assert [event["activity"] for event in payload["events"]] == ["Create", "Approve", "Review", "Ship"]
    assert payload["duration_seconds"] == 18000.0


def test_variants_endpoint_returns_counts_and_percentage(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    payload = client.get(f"/api/logs/{log_id}/variants").json()

    assert payload["total_cases"] == 2
    assert payload["total_variants"] == 2
    assert payload["variants"][0]["case_count"] == 1
    assert payload["variants"][0]["percentage"] == 50.0
    assert payload["variants"][0]["activity_sequence"]


def test_case_and_variant_unknowns_return_404(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    assert client.get("/api/logs/missing/cases").status_code == 404
    assert client.get(f"/api/logs/{log_id}/cases/missing").status_code == 404
    assert client.get("/api/logs/missing/variants").status_code == 404
