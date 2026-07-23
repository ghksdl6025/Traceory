from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import Workbook

from process_app.config import settings
from process_app.main import create_app


def xlsx_log() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["case_id", "activity", "timestamp"])
    sheet.append(["1", "Receive", "2026-01-01 09:00:00"])
    sheet.append(["1", "Approve", "2026-01-01 10:00:00"])
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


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


def test_identical_upload_reuses_the_saved_log(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")

    client = TestClient(create_app())
    content = b"case_id,activity,timestamp\n1,A,2024-01-01\n"
    first = client.post("/api/logs/upload", files={"file": ("same.csv", content, "text/csv")}).json()
    second = client.post("/api/logs/upload", files={"file": ("same.csv", content, "text/csv")}).json()

    assert second["log_id"] == first["log_id"]
    assert second["content_hash"] == first["content_hash"]
    assert client.get("/api/logs").json()[0]["log_id"] == first["log_id"]


def test_same_filename_with_changed_content_creates_a_new_version(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")

    client = TestClient(create_app())
    first = client.post(
        "/api/logs/upload",
        files={"file": ("changed.csv", b"case_id,activity\n1,A\n", "text/csv")},
    ).json()
    second = client.post(
        "/api/logs/upload",
        files={"file": ("changed.csv", b"case_id,activity\n1,B\n", "text/csv")},
    ).json()

    assert second["log_id"] != first["log_id"]
    assert second["content_hash"] != first["content_hash"]
    assert (first["version"], second["version"]) == (1, 2)


def test_xlsx_log_upload_profiles_and_builds_process_map(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "runs_dir", tmp_path / "runs")
    monkeypatch.setattr(settings, "artifacts_dir", tmp_path / "artifacts")

    client = TestClient(create_app())
    response = client.post(
        "/api/logs/upload",
        files={
            "file": (
                "event_log.xlsx",
                xlsx_log(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["detected_format"] == "xlsx"
    assert payload["columns"] == ["case_id", "activity", "timestamp"]
    assert payload["row_count"] == 2
    assert client.get(f"/api/logs/{payload['log_id']}/profile").status_code == 200
    process_map = client.get(f"/api/logs/{payload['log_id']}/process-map").json()
    assert {(edge["source"], edge["target"]) for edge in process_map["edges"]} == {
        ("Receive", "Approve")
    }
