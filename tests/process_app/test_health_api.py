from fastapi.testclient import TestClient

from process_app.main import create_app


def test_health_api():
    response = TestClient(create_app()).get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
