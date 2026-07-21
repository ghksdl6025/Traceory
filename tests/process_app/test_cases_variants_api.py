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


def upload(client: TestClient, content: bytes) -> str:
    response = client.post(
        "/api/logs/upload",
        files={"file": ("sample.csv", content, "text/csv")},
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
2,Review,2024-01-02T04:00:00Z,u4
2,Ship,2024-01-02T05:00:00Z,u3
"""


def test_case_list_returns_paginated_summaries(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    payload = client.get(f"/api/logs/{log_id}/cases?limit=1").json()

    assert payload["total_cases"] == 2
    assert payload["filtered_cases"] == 2
    assert payload["available_filters"]
    assert payload["limit"] == 1
    assert len(payload["cases"]) == 1
    assert payload["cases"][0]["case_id"] == "1"
    assert payload["cases"][0]["event_count"] == 3
    assert payload["cases"][0]["variant"] == "Create -> Approve -> Ship"


def test_case_list_can_filter_in_backend(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    payload = client.get(f"/api/logs/{log_id}/cases?filter_key=path_risk").json()
    assert payload["filtered_cases"] == 0

    payload = client.get(f"/api/logs/{log_id}/cases?filter_key=performance_slow").json()
    assert payload["selected_filter_key"] == "performance_slow"
    assert payload["filtered_cases"] == 1
    assert payload["cases"][0]["case_id"] == "2"


def test_case_detail_returns_ordered_events(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    payload = client.get(f"/api/logs/{log_id}/cases/2").json()

    assert payload["case_id"] == "2"
    assert payload["event_count"] == 4
    assert [event["activity"] for event in payload["events"]] == ["Create", "Approve", "Review", "Ship"]
    assert payload["duration_seconds"] == 18000.0


def test_variants_endpoint_returns_counts_and_percentage(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    payload = client.get(f"/api/logs/{log_id}/variants").json()

    assert payload["total_cases"] == 2
    assert payload["total_variants"] == 2
    assert payload["variants"][0]["case_count"] == 1
    assert payload["variants"][0]["percentage"] == 50.0
    assert payload["variants"][0]["activity_sequence"]


def test_case_and_variant_unknowns_return_404(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    assert client.get("/api/logs/missing/cases").status_code == 404
    assert client.get(f"/api/logs/{log_id}/cases/missing").status_code == 404
    assert client.get("/api/logs/missing/variants").status_code == 404


def test_filter_context_is_shared_by_cases_variants_and_process_map(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())
    params = {
        "start_time": "2024-01-02T00:00:00Z",
        "activity": "Review",
        "attribute_column": "resource",
        "attribute_value": "u4",
        "min_duration_seconds": 18000,
    }

    cases = client.get(f"/api/logs/{log_id}/cases", params=params).json()
    variants = client.get(f"/api/logs/{log_id}/variants", params=params).json()
    process_map = client.get(f"/api/logs/{log_id}/process-map", params=params).json()

    assert cases["filtered_cases"] == 1
    assert cases["cases"][0]["case_id"] == "2"
    assert variants["total_cases"] == 1
    assert variants["variants"][0]["activity_sequence"] == ["Create", "Approve", "Review", "Ship"]
    assert process_map["summary"]["case_count"] == 1
    assert {node["id"] for node in process_map["nodes"]} == {"Create", "Approve", "Review", "Ship"}


def test_variant_and_duration_bounds_filter_complete_cases(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    response = client.get(
        f"/api/logs/{log_id}/cases",
        params={
            "variant": "Create -> Approve -> Ship",
            "max_duration_seconds": 10800,
        },
    )

    assert response.status_code == 200
    assert [case["case_id"] for case in response.json()["cases"]] == ["1"]


def test_filter_options_expose_log_bounds_and_attribute_values(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    payload = client.get(
        f"/api/logs/{log_id}/filter-options",
        params={"attribute_column": "resource"},
    ).json()

    assert payload["time_start"] == "2024-01-01T00:00:00+00:00"
    assert payload["time_end"] == "2024-01-02T05:00:00+00:00"
    assert payload["duration_min_seconds"] == 10800.0
    assert payload["duration_max_seconds"] == 18000.0
    assert {item["value"] for item in payload["activities"]} == {"Create", "Approve", "Review", "Ship"}
    assert payload["attribute_columns"] == ["resource"]
    assert {item["value"] for item in payload["attribute_values"]} == {"u1", "u2", "u3", "u4"}


def test_variant_comparison_returns_counts_durations_and_path_differences(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    payload = client.get(
        f"/api/logs/{log_id}/variant-comparison",
        params={
            "left_variant": "Create -> Approve -> Ship",
            "right_variant": "Create -> Approve -> Review -> Ship",
        },
    ).json()

    assert payload["left"]["case_count"] == 1
    assert payload["right"]["average_duration_seconds"] == 18000.0
    assert payload["right_only_activities"] == ["Review"]
    assert "Approve -> Review" in payload["right_only_transitions"]
    assert payload["average_duration_difference_seconds"] == -7200.0


def test_invalid_filter_ranges_are_rejected(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    time_response = client.get(
        f"/api/logs/{log_id}/cases",
        params={
            "start_time": "2024-01-03T00:00:00Z",
            "end_time": "2024-01-01T00:00:00Z",
        },
    )
    duration_response = client.get(
        f"/api/logs/{log_id}/cases",
        params={"min_duration_seconds": 20, "max_duration_seconds": 10},
    )

    assert time_response.status_code == 400
    assert duration_response.status_code == 400
