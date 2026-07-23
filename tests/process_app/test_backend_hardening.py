from pathlib import Path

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


def test_cors_preflight_allows_local_frontend(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)

    response = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_unsupported_upload_extension_rejected(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)

    response = client.post(
        "/api/logs/upload",
        files={"file": ("sample.txt", b"case_id,activity\n1,A\n", "text/plain")},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["error_code"] == "unsupported_file_type"


def test_too_large_upload_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_size_mb", 0)
    client = configure_tmp_app(tmp_path, monkeypatch)

    response = client.post(
        "/api/logs/upload",
        files={"file": ("sample.csv", b"case_id,activity\n1,A\n", "text/csv")},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["error_code"] == "upload_too_large"


def test_empty_csv_profile_returns_clear_error(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    upload = client.post(
        "/api/logs/upload",
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert upload.status_code == 200

    response = client.get(f"/api/logs/{upload.json()['log_id']}/profile")

    assert response.status_code == 400
    assert response.json()["detail"]["error_code"] == "invalid_csv"


def test_invalid_encoded_csv_preview_returns_clear_error(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    upload = client.post(
        "/api/logs/upload",
        files={"file": ("bad.csv", b"\xff\xfe\x00\x00", "text/csv")},
    )
    assert upload.status_code == 200

    response = client.get(f"/api/logs/{upload.json()['log_id']}/preview")

    assert response.status_code == 400
    assert response.json()["detail"]["error_code"] == "invalid_csv"


def test_unknown_resources_return_structured_404(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)

    assert client.get("/api/logs/missing").json()["detail"]["error_code"] == "log_not_found"
    assert client.get("/api/runs/missing").json()["detail"]["error_code"] == "run_not_found"
    assert client.get("/api/runs/missing/artifacts/nope").json()["detail"]["error_code"] == "artifact_not_found"


def test_env_example_exists_and_env_is_ignored():
    assert Path(".env.example").exists()
    assert ".env" in Path(".gitignore").read_text(encoding="utf-8").splitlines()
