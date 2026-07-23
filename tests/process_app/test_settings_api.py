from fastapi.testclient import TestClient

from process_app.config import settings
from process_app.main import create_app


def test_settings_api_stores_model_and_encrypted_key(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "app_settings_path", tmp_path / "app_settings.json")
    monkeypatch.setattr("process_app.services.app_settings_service._protect", lambda value: f"encrypted:{value}")
    monkeypatch.setattr("process_app.services.app_settings_service._unprotect", lambda value: value.removeprefix("encrypted:"))

    client = TestClient(create_app())

    response = client.put(
        "/api/settings",
        json={"openai_api_key": "sk-test", "openai_model": "gpt-test"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["openai_api_key_configured"] is True
    assert payload["openai_model"] == "gpt-test"
    assert "gpt-5.5" in payload["openai_model_choices"]
    assert payload["encryption"] == "windows_dpapi"

    health = client.get("/health").json()
    assert health["ai_configured"] is True
    assert health["ai_model"] == "gpt-test"

    client.put("/api/settings", json={"clear_openai_api_key": True, "openai_model": "gpt-test"})


def test_storage_cleanup_keeps_uploaded_logs(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "runs_dir", tmp_path / "runs")
    monkeypatch.setattr(settings, "artifacts_dir", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "conversations_dir", tmp_path / "conversations")
    monkeypatch.setattr(settings, "documents_dir", tmp_path / "documents")
    monkeypatch.setattr(settings, "web_evidence_cache_dir", tmp_path / "web_evidence_cache")

    settings.uploads_dir.mkdir()
    settings.runs_dir.mkdir()
    settings.artifacts_dir.mkdir()
    (tmp_path / "analysis_cache").mkdir()
    (settings.web_evidence_cache_dir).mkdir()
    upload = settings.uploads_dir / "log.csv"
    upload.write_text("case,activity,time\n1,A,2026-01-01\n", encoding="utf-8")
    (settings.runs_dir / "run.json").write_text("{}", encoding="utf-8")
    (settings.artifacts_dir / "trace.csv").write_text("x", encoding="utf-8")
    (tmp_path / "analysis_cache" / "profile.json").write_text("{}", encoding="utf-8")
    (settings.web_evidence_cache_dir / "web.json").write_text("{}", encoding="utf-8")

    client = TestClient(create_app())

    assert client.get("/api/settings/storage").status_code == 200
    assert client.post("/api/settings/storage/clear-caches").status_code == 200
    assert client.post("/api/settings/storage/clear-runtime-artifacts").status_code == 200
    assert upload.exists()
    assert not (settings.runs_dir / "run.json").exists()
    assert not (settings.artifacts_dir / "trace.csv").exists()
    assert not (tmp_path / "analysis_cache" / "profile.json").exists()
    assert not (settings.web_evidence_cache_dir / "web.json").exists()
