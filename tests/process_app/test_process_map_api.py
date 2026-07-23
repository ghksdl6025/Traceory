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


def upload(client: TestClient, content: bytes) -> str:
    response = client.post(
        "/api/logs/upload",
        files={"file": ("sample.csv", content, "text/csv")},
    )
    assert response.status_code == 200
    return response.json()["log_id"]


def standard_csv() -> bytes:
    return b"""case_id,activity,timestamp
1,Create,2024-01-01T00:00:00Z
1,Approve,2024-01-01T01:00:00Z
1,Ship,2024-01-01T03:00:00Z
2,Create,2024-01-02T00:00:00Z
2,Approve,2024-01-02T02:00:00Z
2,Ship,2024-01-02T05:00:00Z
"""


def test_process_map_returns_nodes_and_edges(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    payload = client.get(f"/api/logs/{log_id}/process-map").json()

    assert payload["summary"]["case_count"] == 2
    assert payload["summary"]["event_count"] == 6
    assert payload["summary"]["activity_count"] == 3
    assert {node["id"] for node in payload["nodes"]} == {"Create", "Approve", "Ship"}
    assert {(edge["source"], edge["target"]) for edge in payload["edges"]} == {
        ("Create", "Approve"),
        ("Approve", "Ship"),
    }


def test_process_map_counts_and_start_end_flags_are_correct(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    nodes = {node["id"]: node for node in client.get(f"/api/logs/{log_id}/process-map").json()["nodes"]}

    assert nodes["Create"]["count"] == 2
    assert nodes["Create"]["case_count"] == 2
    assert nodes["Create"]["is_start"] is True
    assert nodes["Create"]["is_end"] is False
    assert nodes["Ship"]["is_end"] is True


def test_process_map_edge_counts_and_waiting_time_are_correct(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    edges = {
        (edge["source"], edge["target"]): edge
        for edge in client.get(f"/api/logs/{log_id}/process-map?metric=performance").json()["edges"]
    }

    assert edges[("Create", "Approve")]["count"] == 2
    assert edges[("Create", "Approve")]["case_count"] == 2
    assert edges[("Create", "Approve")]["avg_waiting_seconds"] == 5400.0
    assert edges[("Approve", "Ship")]["median_waiting_seconds"] == 9000.0


def test_process_map_respects_case_filter_key(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, b"""case_id,activity,timestamp
1,Create,2024-01-01T00:00:00Z
1,Approve,2024-01-01T01:00:00Z
1,Ship,2024-01-01T02:00:00Z
2,Create,2024-01-02T00:00:00Z
2,Reject,2024-01-02T01:00:00Z
""")

    client.post(
        f"/api/logs/{log_id}/process-context",
        json={
            "summary": "A generic review process.",
            "suggested_case_filters": [
                {
                    "label": "Approved paths",
                    "include_terms": ["Approve"],
                    "match": "any",
                }
            ],
        },
    )
    payload = client.get(f"/api/logs/{log_id}/process-map?filter_key=ai_0").json()

    assert payload["selected_filter_key"] == "ai_0"
    assert payload["summary"]["case_count"] == 1
    assert payload["summary"]["event_count"] == 3
    assert {node["id"] for node in payload["nodes"]} == {"Create", "Approve", "Ship"}
    assert {(edge["source"], edge["target"]) for edge in payload["edges"]} == {
        ("Create", "Approve"),
        ("Approve", "Ship"),
    }


def test_process_map_missing_timestamp_returns_warning(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, b"case_id,activity\n1,A\n1,B\n")

    payload = client.get(f"/api/logs/{log_id}/process-map").json()

    assert payload["edges"][0]["avg_waiting_seconds"] is None
    assert "missing_timestamp" in payload["warnings"]


def test_process_map_unknown_log_id_returns_404(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)

    response = client.get("/api/logs/missing/process-map")

    assert response.status_code == 404


def test_process_map_prefers_persisted_user_mapping(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, b"case,task,completeTime\n1,A,2024-01-01\n1,B,2024-01-02\n")
    client.post(
        f"/api/logs/{log_id}/column-mapping",
        json={
            "case_id_column": "case",
            "activity_column": "task",
            "timestamp_column": "completeTime",
        },
    )

    payload = client.get(f"/api/logs/{log_id}/process-map").json()

    assert payload["mapping"]["activity_column"] == "task"
    assert payload["nodes"][0]["id"] in {"A", "B"}
    assert payload["edges"][0]["source"] == "A"


def test_process_map_limits_are_respected(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    payload = client.get(f"/api/logs/{log_id}/process-map?max_nodes=2&max_edges=1").json()

    assert len(payload["nodes"]) <= 2
    assert len(payload["edges"]) <= 1


def test_process_map_empty_csv_returns_clear_error(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, b"")

    response = client.get(f"/api/logs/{log_id}/process-map")

    assert response.status_code == 400
    assert response.json()["detail"]["error_code"] == "invalid_csv"


def test_repository_sample_logs_support_workbench_endpoints(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)

    for sample_name in ["sample_log2.csv", "sample_log3.csv"]:
        log_id = upload(client, Path("data", sample_name).read_bytes())

        profile = client.get(f"/api/logs/{log_id}/profile").json()
        process_map = client.get(f"/api/logs/{log_id}/process-map?metric=performance").json()
        cases = client.get(f"/api/logs/{log_id}/cases").json()
        variants = client.get(f"/api/logs/{log_id}/variants").json()

        assert profile["case_count"] > 0
        assert profile["event_count"] > 0
        assert process_map["nodes"]
        assert cases["cases"]
        assert variants["variants"]


def test_sample_log3_supports_user_confirmed_column_mapping(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, Path("data", "sample_log3.csv").read_bytes())

    log = client.get(f"/api/logs/{log_id}").json()
    assert "Process context has not been inferred yet" in log["process_context"]["summary"]
    assert "Approval rate" not in log["process_context"]["suggested_kpis"]

    preview = client.get(f"/api/logs/{log_id}/preview").json()
    assert {"Case ID", "Activity", "Complete Timestamp"}.issubset(set(preview["columns"]))

    mapping_response = client.post(
        f"/api/logs/{log_id}/column-mapping",
        json={
            "case_id_column": "Case ID",
            "activity_column": "Activity",
            "timestamp_column": "Complete Timestamp",
            "resource_column": "Resource",
        },
    )
    assert mapping_response.status_code == 200

    profile = client.get(f"/api/logs/{log_id}/profile").json()
    process_map = client.get(f"/api/logs/{log_id}/process-map?metric=performance").json()
    cases = client.get(f"/api/logs/{log_id}/cases").json()
    variants = client.get(f"/api/logs/{log_id}/variants").json()

    assert profile["case_count"] > 0
    assert profile["event_count"] > 0
    assert process_map["nodes"]
    assert cases["cases"]
    assert variants["variants"]


def test_process_map_keeps_rare_start_and_end_activities(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    rows = ["case_id,activity,timestamp"]
    for case_id in range(1, 21):
        rows.extend([
            f"{case_id},Common start,2024-01-01T00:00:00Z",
            f"{case_id},Common end,2024-01-01T01:00:00Z",
        ])
    rows.extend([
        "21,Rare start,2024-01-01T00:00:00Z",
        "21,Rare end,2024-01-01T01:00:00Z",
    ])
    log_id = upload(client, ("\n".join(rows) + "\n").encode())

    nodes = {
        node["id"]: node
        for node in client.get(f"/api/logs/{log_id}/process-map").json()["nodes"]
    }

    assert nodes["Rare start"]["is_start"] is True
    assert nodes["Rare end"]["is_end"] is True
