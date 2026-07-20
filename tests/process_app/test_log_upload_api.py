from fastapi.testclient import TestClient

from process_app.config import settings
from process_app.main import create_app


def test_log_upload_and_get_api(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "runs_dir", tmp_path / "runs")
    monkeypatch.setattr(settings, "artifacts_dir", tmp_path / "artifacts")

    client = TestClient(create_app())
    response = client.post(
        "/api/logs/upload",
        files={"file": ("sample.csv", b"case_id,activity\n1,A\n", "text/csv")},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["log_id"]
    assert payload["original_filename"] == "sample.csv"
    assert payload["file_size_bytes"] > 0
    assert payload["detected_format"] == "csv"
    assert payload["columns"] == ["case_id", "activity"]
    assert payload["row_count"] == 1
    assert payload["detected_case_column"] == "case_id"
    assert payload["detected_activity_column"] == "activity"

    get_response = client.get(f"/api/logs/{payload['log_id']}")
    assert get_response.status_code == 200
    assert get_response.json()["stored_path"] == payload["stored_path"]


def test_log_upload_detects_common_spaced_columns_and_lists_logs(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "runs_dir", tmp_path / "runs")
    monkeypatch.setattr(settings, "artifacts_dir", tmp_path / "artifacts")

    client = TestClient(create_app())
    response = client.post(
        "/api/logs/upload",
        files={
            "file": (
                "sample_log3.csv",
                b"Case ID,Activity,Resource,Complete Timestamp,outcome\nN1,Create Fine,548,2001-01-02 00:00:00,open\n",
                "text/csv",
            )
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["detected_case_column"] == "Case ID"
    assert payload["detected_activity_column"] == "Activity"
    assert payload["detected_timestamp_column"] == "Complete Timestamp"
    assert payload["detected_resource_column"] == "Resource"

    logs = client.get("/api/logs").json()
    assert [item["log_id"] for item in logs] == [payload["log_id"]]


def test_log_delete_removes_upload_from_index(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "runs_dir", tmp_path / "runs")
    monkeypatch.setattr(settings, "artifacts_dir", tmp_path / "artifacts")

    client = TestClient(create_app())
    payload = client.post(
        "/api/logs/upload",
        files={"file": ("delete_me.csv", b"case_id,activity\n1,A\n", "text/csv")},
    ).json()

    response = client.delete(f"/api/logs/{payload['log_id']}")

    assert response.status_code == 200
    assert client.get(f"/api/logs/{payload['log_id']}").status_code == 404
    assert client.get("/api/logs").json() == []
