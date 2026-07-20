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
