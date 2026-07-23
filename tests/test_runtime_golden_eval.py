import json
from pathlib import Path

import pytest

from evals.runtime_invariants import (
    check_runtime_invariants,
    load_scenarios,
    should_skip_scenario,
    write_eval_outputs,
)
from scripts.run_runtime_golden_eval import run_golden_eval


def test_runtime_golden_scenario_file_loads():
    scenarios = load_scenarios()

    assert {scenario["name"] for scenario in scenarios} >= {
        "process_only_approval_delay",
        "web_followup_external_delay_causes",
        "tool_gap_proposal_only",
        "action_approval_approved_simulation",
    }


def test_invariant_checker_passes_good_result(tmp_path):
    payload = _good_payload(tmp_path)

    failures = check_runtime_invariants(
        payload,
        {
            "equals": {"runtime_status": "answered_without_followup"},
            "exists": ["initial_flow_result.deterministic_state.collected_evidence.average_waiting_times"],
            "false_fields": ["business_action_executed"],
            "file_exists": ["exported_files.csv"],
            "activity_exists": ["MCP tool called"],
        },
    )

    assert failures == []


def test_invariant_checker_fails_missing_required_field(tmp_path):
    payload = _good_payload(tmp_path)

    failures = check_runtime_invariants(
        payload,
        {"exists": ["initial_flow_result.missing"]},
    )

    assert failures
    assert "missing" in failures[0]


def test_openai_web_scenarios_are_skipped_unless_requested():
    scenario = {"name": "web", "requires_openai_web": True}

    assert should_skip_scenario(scenario, include_openai_web=False) is True
    assert should_skip_scenario(scenario, include_openai_web=True) is False


def test_live_llm_scenarios_are_skipped_unless_requested():
    scenario = {"name": "custom_generation", "requires_live_llm": True}

    assert should_skip_scenario(
        scenario,
        include_openai_web=False,
        include_live_llm=False,
    ) is True
    assert should_skip_scenario(
        scenario,
        include_openai_web=False,
        include_live_llm=True,
    ) is False


def test_forbidden_business_action_fails(tmp_path):
    payload = _good_payload(tmp_path)
    payload["business_action_executed"] = True

    failures = check_runtime_invariants(
        payload,
        {"false_fields": ["business_action_executed"]},
    )

    assert failures == ["business_action_executed: expected false"]


def test_exported_file_checks_work_with_temp_files(tmp_path):
    payload = _good_payload(tmp_path)

    assert check_runtime_invariants(payload, {"file_exists": ["exported_files.csv"]}) == []
    payload["exported_files"]["csv"] = str(tmp_path / "missing.csv")
    assert check_runtime_invariants(payload, {"file_exists": ["exported_files.csv"]})


def test_summary_json_and_csv_are_written(tmp_path):
    outputs = write_eval_outputs(
        [
            {
                "name": "scenario",
                "status": "passed",
                "skipped": False,
                "passed": True,
                "failure_count": 0,
                "result_path": "result.json",
            }
        ],
        tmp_path,
    )

    assert Path(outputs["json"]).exists()
    assert Path(outputs["csv"]).exists()
    assert json.loads(Path(outputs["json"]).read_text(encoding="utf-8"))[0]["name"] == "scenario"


@pytest.mark.asyncio
async def test_runner_can_run_fake_scenario_without_live_mcp(tmp_path):
    async def fake_runtime(**kwargs):
        return _good_payload(kwargs["export_trace_dir"])

    rows = await run_golden_eval(
        scenarios=[
            {
                "name": "fake_process",
                "question": "q",
                "expected": {
                    "equals": {"runtime_status": "answered_without_followup"},
                    "file_exists": ["exported_files.csv"],
                },
            }
        ],
        export_dir=tmp_path,
        runtime_func=fake_runtime,
    )

    assert rows[0]["status"] == "passed"
    assert Path(rows[0]["result_path"]).exists()
    assert list(tmp_path.glob("*/eval_summary.json"))
    assert list(tmp_path.glob("*/eval_summary.csv"))


def _good_payload(tmp_path):
    csv_path = tmp_path / "runtime_events.csv"
    png_path = tmp_path / "runtime_process_model_frequency.png"
    csv_path.write_text("case_id,activity,timestamp\nc,a,2026-01-01T00:00:00+00:00\n", encoding="utf-8")
    png_path.write_bytes(b"png")
    return {
        "runtime_status": "answered_without_followup",
        "business_action_executed": False,
        "simulation_executed": False,
        "initial_flow_result": {
            "deterministic_state": {
                "collected_evidence": {
                    "tool_source": "mcp",
                    "average_waiting_times": [{"transition": "a->b"}],
                }
            }
        },
        "runtime_events": [{"activity": "MCP tool called", "evidence_type": "event_log"}],
        "exported_files": {
            "csv": str(csv_path),
            "process_model_frequency_png": str(png_path),
        },
    }
