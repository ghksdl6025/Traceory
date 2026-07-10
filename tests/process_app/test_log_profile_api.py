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


def upload(client: TestClient, content: bytes, filename: str = "sample.csv") -> str:
    response = client.post(
        "/api/logs/upload",
        files={"file": (filename, content, "text/csv")},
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
2,Ship,2024-01-02T05:00:00Z,u3
"""


def test_preview_endpoint_returns_columns_and_rows(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    response = client.get(f"/api/logs/{log_id}/preview?limit=2")

    payload = response.json()
    assert response.status_code == 200
    assert payload["columns"] == ["case_id", "activity", "timestamp", "resource"]
    assert len(payload["rows"]) == 2
    assert payload["row_count"] == 6
    assert payload["preview_limit"] == 2


def test_profile_endpoint_detects_standard_columns(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    payload = client.get(f"/api/logs/{log_id}/profile").json()

    assert payload["detected_mapping"] == {
        "case_id_column": "case_id",
        "activity_column": "activity",
        "timestamp_column": "timestamp",
        "resource_column": "resource",
    }
    assert payload["validation_issues"] == []


def test_profile_endpoint_reports_missing_required_columns(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, b"foo,bar\n1,A\n")

    payload = client.get(f"/api/logs/{log_id}/profile").json()

    codes = {issue["code"] for issue in payload["validation_issues"]}
    assert "missing_case_column" in codes
    assert "missing_activity_column" in codes
    assert "missing_timestamp_column" in codes


def test_profile_endpoint_computes_counts_and_variants(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    payload = client.get(f"/api/logs/{log_id}/profile").json()

    assert payload["case_count"] == 2
    assert payload["event_count"] == 6
    assert payload["activity_count"] == 3
    assert payload["activities"] == ["Approve", "Create", "Ship"]
    assert payload["top_variants"][0] == {"variant": "Create -> Approve -> Ship", "count": 2}
    assert payload["simple_bottleneck_candidates"][0]["transition"] == "Approve -> Ship"


def test_column_mapping_endpoint_persists_mapping(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, b"case,task,completeTime\n1,A,2024-01-01\n")

    response = client.post(
        f"/api/logs/{log_id}/column-mapping",
        json={
            "case_id_column": "case",
            "activity_column": "task",
            "timestamp_column": "completeTime",
        },
    )

    assert response.status_code == 200
    assert response.json()["column_mapping"]["activity_column"] == "task"


def test_profile_endpoint_prefers_persisted_user_mapping(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, b"case,task,completeTime\n1,A,2024-01-01\n1,B,2024-01-02\n")
    client.post(
        f"/api/logs/{log_id}/column-mapping",
        json={
            "case_id_column": "case",
            "activity_column": "task",
            "timestamp_column": "completeTime",
        },
    )

    payload = client.get(f"/api/logs/{log_id}/profile").json()

    assert payload["detected_mapping"]["activity_column"] == "task"
    assert payload["activity_count"] == 2


def test_unknown_log_id_returns_404(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)

    assert client.get("/api/logs/missing/preview").status_code == 404
    assert client.get("/api/logs/missing/profile").status_code == 404
    assert client.post("/api/logs/missing/column-mapping", json={}).status_code == 404
