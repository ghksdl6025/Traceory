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
