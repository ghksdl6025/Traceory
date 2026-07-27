from pathlib import Path
import shutil

from fastapi.testclient import TestClient
import pandas as pd

from process_app.config import settings
from process_app.main import create_app


def test_process_story_returns_structured_404_for_missing_journey(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    response = TestClient(create_app()).get("/api/journeys/missing/process-story")

    assert response.status_code == 404
    assert response.json()["detail"]["error_code"] == "journey_not_found"


def test_process_story_requires_a_built_journey(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    client = TestClient(create_app())
    journey = _create_journey(client)
    response = client.get(f"/api/journeys/{journey['journey_id']}/process-story")

    assert response.status_code == 409
    assert response.json()["detail"]["error_code"] == "journey_not_built"


def test_built_journey_returns_cached_deterministic_story(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    client = TestClient(create_app())
    journey = _build_journey(client)

    first = client.get(f"/api/journeys/{journey['journey_id']}/process-story")
    second = client.get(f"/api/journeys/{journey['journey_id']}/process-story")

    assert first.status_code == second.status_code == 200
    payload = first.json()
    assert payload["lifecycle_status"] == "ready"
    assert payload["findings"]
    assert [stage["label"] for stage in payload["stages"]] == [
        "Ordered",
        "Shipped",
        "Delivered",
    ]
    assert payload["transitions"]
    assert payload == second.json()


def test_process_story_degrades_without_usable_timestamps(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    client = TestClient(create_app())
    journey = _build_journey(client)
    generated = client.get(f"/api/logs/{journey['generated_log_id']}").json()
    path = Path(generated["stored_path"])
    frame = pd.read_csv(path)
    frame["timestamp"] = "not-a-timestamp"
    frame.to_csv(path, index=False)
    shutil.rmtree(tmp_path / "analysis_cache", ignore_errors=True)

    response = client.get(f"/api/journeys/{journey['journey_id']}/process-story")

    assert response.status_code == 200
    assert response.json()["lifecycle_status"] == "degraded"
    assert response.json()["transitions"] == []
    assert "duration_unavailable" in {
        limitation["code"] for limitation in response.json()["limitations"]
    }, response.json()


def test_process_story_reports_rework_with_source_evidence(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    client = TestClient(create_app())
    journey = _build_journey(client)
    generated = client.get(f"/api/logs/{journey['generated_log_id']}").json()
    path = Path(generated["stored_path"])
    frame = pd.read_csv(path)
    case_id = frame.loc[0, "case_id"]
    frame.loc[frame["case_id"] == case_id, "activity"] = ["Ordered", "Shipped", "Ordered"]
    frame.to_csv(path, index=False)
    shutil.rmtree(tmp_path / "analysis_cache", ignore_errors=True)

    response = client.get(f"/api/journeys/{journey['journey_id']}/process-story")

    assert response.status_code == 200
    findings = response.json()["findings"]
    assert findings
    finding = next(
        item
        for item in findings
        if "Ordered -> Shipped -> Ordered" in item["observed_fact"]
    )
    assert finding["finding_type"] == "rework"
    assert finding["affected_case_ids"] == [case_id]
    expected_rank = round(
        0.50 * finding["affected_case_count"] / response.json()["scope"]["case_count"]
        + 0.30 * min((1 / response.json()["scope"]["event_count"]) / 0.25, 1)
        + 0.20 * finding["confidence"]["score"],
        6,
    )
    assert finding["rank_score"] == expected_rank
    assert finding["evidence_refs"][0]["source_log_id"]
    assert finding["evidence_refs"][0]["source_filename"]
    assert finding["evidence_refs"][0]["source_row_number"]


def _create_journey(client: TestClient) -> dict:
    log_ids = []
    for filename in ("01_orders.xlsx", "04_shipments.xlsx"):
        content = (Path("data/multi_file_demo") / filename).read_bytes()
        response = client.post("/api/logs/upload", files={"file": (filename, content)})
        assert response.status_code == 200
        log_ids.append(response.json()["log_id"])
    return client.post("/api/journeys", json={"log_ids": log_ids}).json()


def _build_journey(client: TestClient) -> dict:
    journey = _create_journey(client)
    suggestions = client.get(
        f"/api/journeys/{journey['journey_id']}/relationship-suggestions"
    ).json()
    client.post(
        f"/api/journeys/{journey['journey_id']}/relationship",
        json={"suggestion_id": suggestions["suggestions"][0]["suggestion_id"]},
    )
    client.post(f"/api/journeys/{journey['journey_id']}/investigation-reviewed")
    steps = client.get(f"/api/journeys/{journey['journey_id']}/step-suggestions").json()["steps"]
    client.post(f"/api/journeys/{journey['journey_id']}/steps", json={"steps": steps})
    return client.post(f"/api/journeys/{journey['journey_id']}/build").json()
