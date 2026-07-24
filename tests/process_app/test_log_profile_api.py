from fastapi.testclient import TestClient

from process_app.config import settings
from process_app.main import create_app
from process_app.services.app_settings_service import AppSettingsService
from process_app.services.process_context_service import ProcessContextService, _build_prompt


def configure_tmp_app(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "runs_dir", tmp_path / "runs")
    monkeypatch.setattr(settings, "artifacts_dir", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "proposal_store_path", tmp_path / "runs" / "proposals.json")
    return TestClient(create_app())


def upload(client: TestClient, content: bytes, filename: str = "sample.csv") -> str:
    response = client.post(
        "/api/logs/upload",
        files={"file": (filename, content, "text/csv")},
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
2,Ship,2024-01-02T05:00:00Z,u3
"""


def test_preview_endpoint_returns_columns_and_rows(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    response = client.get(f"/api/logs/{log_id}/preview?limit=2")

    payload = response.json()
    assert response.status_code == 200
    assert payload["columns"] == ["case_id", "activity", "timestamp", "resource"]
    assert len(payload["rows"]) == 2
    assert payload["row_count"] == 6
    assert payload["preview_limit"] == 2


def test_profile_endpoint_detects_standard_columns(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    payload = client.get(f"/api/logs/{log_id}/profile").json()

    assert payload["detected_mapping"] == {
        "case_id_column": "case_id",
        "activity_column": "activity",
        "timestamp_column": "timestamp",
        "resource_column": "resource",
    }
    assert payload["validation_issues"] == []


def test_profile_endpoint_reports_missing_required_columns(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, b"foo,bar\n1,A\n")

    payload = client.get(f"/api/logs/{log_id}/profile").json()

    codes = {issue["code"] for issue in payload["validation_issues"]}
    assert "missing_case_column" in codes
    assert "missing_activity_column" in codes
    assert "missing_timestamp_column" in codes


def test_profile_endpoint_computes_counts_and_variants(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    payload = client.get(f"/api/logs/{log_id}/profile").json()

    assert payload["case_count"] == 2
    assert payload["event_count"] == 6
    assert payload["activity_count"] == 3
    assert payload["activities"] == ["Approve", "Create", "Ship"]
    assert payload["top_variants"][0] == {"variant": "Create -> Approve -> Ship", "count": 2}
    assert payload["simple_bottleneck_candidates"][0]["transition"] == "Approve -> Ship"


def test_profile_endpoint_returns_backend_domain_kpis(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, b"""case_id,activity,timestamp
1,start_event_Loan application received,2024-01-01T00:00:00Z
1,Approve application,2024-01-01T04:00:00Z
1,end_event_Loan application approved,2024-01-01T08:00:00Z
2,start_event_Loan application received,2024-01-02T00:00:00Z
2,Return application back to applicant,2024-01-02T01:00:00Z
2,Receive updated application,2024-01-02T03:00:00Z
2,Reject application,2024-01-02T08:00:00Z
3,start_event_Loan application received,2024-01-03T00:00:00Z
3,Assess loan risk,2024-01-03T02:00:00Z
3,Reject application,2024-01-03T05:00:00Z
""", filename="loan.csv")
    client.post(
        f"/api/logs/{log_id}/process-context",
        json={
            "summary": "Loan application process.",
            "suggested_kpis": [
                "Application-to-decision cycle time",
                "Approval rate",
                "Rework / return-to-applicant rate",
            ],
            "suggested_kpi_definitions": [
                {
                    "label": "Application-to-decision cycle time",
                    "calculation": "average_case_duration",
                },
                {
                    "label": "Approval rate",
                    "calculation": "case_share",
                    "include_activities": ["Approve application"],
                },
                {
                    "label": "Rework / return-to-applicant rate",
                    "calculation": "case_share",
                    "include_activities": ["Return application back to applicant"],
                },
            ],
        },
    )

    payload = client.get(f"/api/logs/{log_id}/profile").json()

    kpis = {item["label"]: item for item in payload["domain_kpis"]}
    assert kpis["Approval rate"]["value"] == "33.3%"
    assert kpis["Rework / return-to-applicant rate"]["value"] == "33.3%"
    assert kpis["Application-to-decision cycle time"]["value"] == "7.0h"
    assert all(item["source"] == "backend_registered_operator" for item in payload["domain_kpis"])


def test_column_mapping_endpoint_persists_mapping(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, b"case,task,completeTime\n1,A,2024-01-01\n")

    response = client.post(
        f"/api/logs/{log_id}/column-mapping",
        json={
            "case_id_column": "case",
            "activity_column": "task",
            "timestamp_column": "completeTime",
        },
    )

    assert response.status_code == 200
    assert response.json()["column_mapping"]["activity_column"] == "task"


def test_profile_endpoint_prefers_persisted_user_mapping(tmp_path, monkeypatch):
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

    payload = client.get(f"/api/logs/{log_id}/profile").json()

    assert payload["detected_mapping"]["activity_column"] == "task"
    assert payload["activity_count"] == 2


def test_unknown_log_id_returns_404(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)

    assert client.get("/api/logs/missing/preview").status_code == 404
    assert client.get("/api/logs/missing/profile").status_code == 404
    assert client.post("/api/logs/missing/column-mapping", json={}).status_code == 404


def test_process_context_inference_uses_llm_result(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, b"""Case ID,Activity,Complete Timestamp
1,Create Fine,2024-01-01
1,Send Fine,2024-01-02
1,Payment,2024-01-03
""")
    client.post(
        f"/api/logs/{log_id}/column-mapping",
        json={
            "case_id_column": "Case ID",
            "activity_column": "Activity",
            "timestamp_column": "Complete Timestamp",
        },
    )

    class FakeSettings(AppSettingsService):
        def get_openai_api_key(self):
            return "test-key"

        def get_openai_model(self):
            return "test-model"

    class FakeResponses:
        def create(self, **kwargs):
            assert kwargs["model"] == "test-model"
            assert "Create Fine" in kwargs["input"]
            return type(
                "Response",
                (),
                {
                    "output_text": (
                        '{"summary":"Fine collection process with notification and payment steps.",'
                        '"suggested_kpis":["Fine-to-payment cycle time","Payment rate","Share of cases requiring penalty addition","Unmapped custom KPI"],'
                        '"suggested_kpi_definitions":['
                        '{"label":"Fine-to-payment cycle time","calculation":"average_case_duration"},'
                        '{"label":"Payment rate","calculation":"case_share","include_activities":["Payment"]},'
                        '{"label":"Share of cases requiring penalty addition","calculation":"case_share","include_activities":["Add penalty"]}'
                        '],'
                        '"suggested_case_filters":['
                        '{"label":"Payment cases","group":"AI suggested","description":"Cases that reached payment","include_terms":["Payment"],"match":"any"}'
                        "]}"
                    )
                },
            )()

    fake_client = type("Client", (), {"responses": FakeResponses()})()
    log = ProcessContextService(settings_service=FakeSettings(), client=fake_client).infer(log_id)

    assert log is not None
    assert log.process_context is not None
    assert log.process_context.summary == "Fine collection process with notification and payment steps."
    assert log.process_context.suggested_kpis == [
        "Fine-to-payment cycle time",
        "Payment rate",
        "Share of cases requiring penalty addition",
        "Unmapped custom KPI",
    ]
    assert log.process_context.suggested_case_filters[0].label == "Payment cases"

    kpis = {item["label"]: item for item in client.get(f"/api/logs/{log_id}/profile").json()["domain_kpis"]}
    assert kpis["Fine-to-payment cycle time"]["source"] == "backend_registered_operator"
    assert kpis["Payment rate"]["value"] == "100.0%"
    assert kpis["Payment rate"]["source"] == "backend_registered_operator"
    assert kpis["Share of cases requiring penalty addition"]["value"] == "0.0%"
    assert "Unmapped custom KPI" not in kpis
    assert all(item["value"] != "Not calculated" for item in kpis.values())

    cases = client.get(f"/api/logs/{log_id}/cases").json()
    ai_filter = next(item for item in cases["available_filters"] if item["label"] == "Payment cases")
    assert ai_filter["case_count"] == 1
    filtered = client.get(f"/api/logs/{log_id}/cases?filter_key={ai_filter['key']}").json()
    assert filtered["filtered_cases"] == 1


def test_process_context_prompt_requests_four_kpis_and_filters():
    prompt = _build_prompt(
        filename="sample.csv",
        columns=["case", "activity"],
        activities=["A (2)"],
        language="German",
    )

    assert "at least 4 suggested_kpis" in prompt
    assert "at least 4 suggested_case_filters" in prompt
    assert "supported calculation" in prompt
    assert "exact activity labels" in prompt
    assert "user-facing JSON values in German" in prompt


def test_profile_and_process_map_are_cached_by_uploaded_content(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())

    first_profile = client.get(f"/api/logs/{log_id}/profile")
    first_map = client.get(f"/api/logs/{log_id}/process-map")
    cached_files = list((tmp_path / "analysis_cache").rglob("*.json"))
    second_profile = client.get(f"/api/logs/{log_id}/profile")
    second_map = client.get(f"/api/logs/{log_id}/process-map")

    assert first_profile.json() == second_profile.json()
    assert first_map.json() == second_map.json()
    assert len(cached_files) >= 2


def test_process_context_reuses_saved_result_unless_forced(tmp_path, monkeypatch):
    client = configure_tmp_app(tmp_path, monkeypatch)
    log_id = upload(client, standard_csv())
    client.post(
        f"/api/logs/{log_id}/process-context",
        json={"summary": "Saved order handling context.", "suggested_kpis": []},
    )

    class MissingKeySettings(AppSettingsService):
        def get_openai_api_key(self):
            return None

    log = ProcessContextService(settings_service=MissingKeySettings()).infer(log_id)

    assert log is not None
    assert log.process_context is not None
    assert log.process_context.summary == "Saved order handling context."
