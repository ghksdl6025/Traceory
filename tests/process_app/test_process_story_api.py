from pathlib import Path
import shutil

from fastapi.testclient import TestClient
import pandas as pd

from process_app.config import settings
from process_app.main import create_app
from process_app.schemas.api_process_story import ProcessStage
from process_app.services.process_story_service import (
    _long_wait_findings,
    _representative_variant,
)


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
    assert payload["lifecycle_status"] == "degraded"
    assert "long_wait_insufficient_samples" in {
        limitation["code"] for limitation in payload["limitations"]
    }
    assert payload["findings"]
    assert [stage["label"] for stage in payload["stages"]] == [
        "Ordered",
        "Shipped",
        "Delivered",
    ]
    assert payload["transitions"]
    stages_by_id = {stage["stage_id"]: stage["label"] for stage in payload["stages"]}
    assert [
        stages_by_id[stage_id] for stage_id in payload["primary_path_stage_ids"]
    ] == ["Ordered", "Shipped", "Delivered"]
    assert payload["branch_stage_ids"] == []
    assert payload == second.json()


def test_representative_variant_prefers_frequency_then_stable_sequence():
    frame = pd.DataFrame(
        [
            {"case_id": "1", "activity": "Start", "timestamp": "2024-01-01T00:00:00"},
            {"case_id": "1", "activity": "Review", "timestamp": "2024-01-01T01:00:00"},
            {"case_id": "1", "activity": "Done", "timestamp": "2024-01-01T02:00:00"},
            {"case_id": "2", "activity": "Start", "timestamp": "2024-01-02T00:00:00"},
            {"case_id": "2", "activity": "Review", "timestamp": "2024-01-02T01:00:00"},
            {"case_id": "2", "activity": "Done", "timestamp": "2024-01-02T02:00:00"},
            {"case_id": "3", "activity": "Start", "timestamp": "2024-01-03T00:00:00"},
            {"case_id": "3", "activity": "Manual", "timestamp": "2024-01-03T01:00:00"},
            {"case_id": "3", "activity": "Done", "timestamp": "2024-01-03T02:00:00"},
        ]
    )
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])

    assert _representative_variant(frame) == ("Start", "Review", "Done")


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


def test_long_wait_finding_uses_statistical_threshold_and_source_evidence():
    work = _wait_events([10, 10, 10, 10, 10, 100, None])

    findings, limitations = _long_wait_findings(work, _wait_stages(), 7)

    assert len(findings) == 1
    finding = findings[0]
    assert finding.finding_type == "long_wait"
    assert finding.affected_case_ids == ["case-6"]
    assert finding.evidence_refs[0].source_log_id == "source-log"
    assert finding.evidence_refs[0].source_filename == "source.csv"
    assert finding.evidence_refs[0].source_row_number is not None
    assert finding.rank_score == round(
        0.50 * (1 / 7) + 0.30 * 1 + 0.20 * 0.65,
        6,
    )
    assert "long_wait_transitions_excluded" in {
        limitation.code for limitation in limitations
    }


def test_long_wait_requires_samples_and_nonzero_baseline():
    normal_findings, normal_limitations = _long_wait_findings(
        _wait_events([10, 11, 9, 10, 11, 9]), _wait_stages(), 6
    )
    sparse_findings, sparse_limitations = _long_wait_findings(
        _wait_events([10, 10, 10, 100]), _wait_stages(), 4
    )
    zero_findings, zero_limitations = _long_wait_findings(
        _wait_events([0, 0, 0, 0, 0, 5]), _wait_stages(), 6
    )

    assert normal_findings == []
    assert normal_limitations == []
    assert sparse_findings == []
    assert "long_wait_insufficient_samples" in {
        limitation.code for limitation in sparse_limitations
    }
    assert zero_findings == []
    assert "long_wait_zero_baseline" in {
        limitation.code for limitation in zero_limitations
    }


def test_story_finding_evidence_resolves_case_and_original_source_row(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    client = TestClient(create_app())
    journey = _build_journey(client)

    story = client.get(f"/api/journeys/{journey['journey_id']}/process-story").json()
    reference = story["findings"][0]["evidence_refs"][0]
    case = client.get(
        f"/api/logs/{journey['generated_log_id']}/cases/{reference['case_id']}"
    )
    source_row = client.get(
        f"/api/logs/{reference['source_log_id']}/source-rows/"
        f"{reference['source_row_number']}"
    )

    assert case.status_code == 200
    assert source_row.status_code == 200
    assert source_row.json()["log_id"] == reference["source_log_id"]
    assert source_row.json()["source_row_number"] == reference["source_row_number"]
    assert source_row.json()["values"]


def _wait_events(waits: list[int | None]) -> pd.DataFrame:
    rows = []
    for index, wait in enumerate(waits, start=1):
        case_id = f"case-{index}"
        rows.append(
            {
                "case_id": case_id,
                "activity": "Start",
                "timestamp": "2024-01-01T00:00:00",
                "source_log_id": "source-log",
                "source_file": "source.csv",
                "source_row_number": index * 2 - 1,
            }
        )
        rows.append(
            {
                "case_id": case_id,
                "activity": "Finish",
                "timestamp": (
                    None
                    if wait is None
                    else f"2024-01-01T00:{wait // 60:02}:{wait % 60:02}"
                ),
                "source_log_id": "source-log",
                "source_file": "source.csv",
                "source_row_number": index * 2,
            }
        )
    frame = pd.DataFrame(rows)
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], errors="coerce")
    return frame


def _wait_stages() -> list[ProcessStage]:
    return [
        ProcessStage(
            stage_id="stage-1",
            label="Start",
            activity_names=["Start"],
            position=1,
            case_count=1,
            event_count=1,
            grouping_source="deterministic",
        ),
        ProcessStage(
            stage_id="stage-2",
            label="Finish",
            activity_names=["Finish"],
            position=2,
            case_count=1,
            event_count=1,
            grouping_source="deterministic",
        ),
    ]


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
