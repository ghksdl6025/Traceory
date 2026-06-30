import csv
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(PROJECT_ROOT))

from orchestration.trace_logger import log_entrypoint_run
from orchestration.process_improvement_event_log import convert_entrypoint_traces_to_event_log
from pi_schemas.router import RouteDecision


def test_route_decision_contract_accepts_current_routes():
    assert RouteDecision(
        route="main_process_improvement",
        reason="Needs full flow.",
    ).route == "main_process_improvement"

    for specialist_type in ["policy", "risk", "action", "process"]:
        decision = RouteDecision(
            route="specialist_handoff",
            specialist_type=specialist_type,
            reason="Single specialist request.",
        )
        assert decision.specialist_type == specialist_type

    assert RouteDecision(
        route="needs_clarification",
        reason="Ambiguous request.",
    ).route == "needs_clarification"


def test_route_decision_contract_rejects_invalid_route():
    with pytest.raises(ValidationError):
        RouteDecision(route="old_single_agent", reason="Legacy route.")


@pytest.mark.asyncio
@pytest.mark.parametrize("specialist_type", ["policy", "risk"])
async def test_entrypoint_dispatches_specialist_routes_without_llm(monkeypatch, specialist_type):
    from orchestration import process_improvement_entrypoint as entrypoint

    calls = []

    async def fake_runner_run(agent, input, max_turns):
        calls.append(agent)

        if len(calls) == 1:
            return SimpleNamespace(
                final_output=RouteDecision(
                    route="specialist_handoff",
                    specialist_type=specialist_type,
                    reason="Specialist-only request.",
                ),
                new_items=[],
            )

        return SimpleNamespace(
            final_output={
                "status": "answered",
                "specialist_type": specialist_type,
                "summary": "offline answer",
            },
            new_items=[],
        )

    monkeypatch.setattr(entrypoint.Runner, "run", fake_runner_run)
    monkeypatch.setattr(entrypoint, "log_entrypoint_run", lambda **kwargs: None)

    result = await entrypoint.run_process_improvement_entrypoint(
        question="Only answer from one specialist perspective.",
        interactive_approval=False,
    )

    routed = result["routed_result"]
    assert routed["mode"] == "specialist_handoff"
    assert routed["selected_specialist"] == specialist_type
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_entrypoint_dispatches_main_flow_without_llm(monkeypatch):
    from orchestration import process_improvement_entrypoint as entrypoint

    async def fake_runner_run(agent, input, max_turns):
        return SimpleNamespace(
            final_output=RouteDecision(
                route="main_process_improvement",
                reason="Needs full flow.",
            ),
            new_items=[],
        )

    async def fake_full_flow(**kwargs):
        return {
            "mode": "main_process_improvement",
            "trace_id": "trace_main_001",
            "status": "answered_without_approval",
        }

    monkeypatch.setattr(entrypoint.Runner, "run", fake_runner_run)
    monkeypatch.setattr(entrypoint, "run_full_process_improvement_flow", fake_full_flow)
    monkeypatch.setattr(entrypoint, "log_entrypoint_run", lambda **kwargs: None)

    result = await entrypoint.run_process_improvement_entrypoint(
        question="Check the process and propose next steps.",
        interactive_approval=False,
    )

    assert result["routed_result"]["mode"] == "main_process_improvement"
    assert result["routed_result"]["trace_id"] == "trace_main_001"


def test_convert_entrypoint_traces_to_unified_event_log(tmp_path):
    trace_path = tmp_path / "entrypoint_runs.jsonl"
    output_path = tmp_path / "process_improvement_event_log.csv"

    records = [
        {
            "event_type": "process_improvement_entrypoint_run",
            "entry_trace_id": "entry_specialist_001",
            "user_input": "Only policy.",
            "started_at": "2026-01-01T00:00:00+00:00",
            "route_decided_at": "2026-01-01T00:00:01+00:00",
            "route_execution_started_at": "2026-01-01T00:00:02+00:00",
            "completed_at": "2026-01-01T00:00:03+00:00",
            "route_decision": {
                "route": "specialist_handoff",
                "specialist_type": "policy",
                "reason": "Policy-only request.",
            },
            "routed_result": {
                "mode": "specialist_handoff",
                "answer": {
                    "status": "answered",
                    "summary": "Policy answer.",
                },
            },
        },
        {
            "event_type": "process_improvement_entrypoint_run",
            "entry_trace_id": "entry_main_001",
            "user_input": "Find the bottleneck.",
            "started_at": "2026-01-01T00:01:00+00:00",
            "route_decided_at": "2026-01-01T00:01:01+00:00",
            "route_execution_started_at": "2026-01-01T00:01:02+00:00",
            "completed_at": "2026-01-01T00:01:04+00:00",
            "route_decision": {
                "route": "main_process_improvement",
                "reason": "Needs event-log evidence.",
            },
            "routed_result": {
                "mode": "main_process_improvement",
                "trace_id": "trace_main_001",
                "deterministic_state": {
                    "trace_events": [
                        {
                            "activity": "collect_required_evidence",
                            "timestamp": "2026-01-01T00:01:03+00:00",
                            "agent_name": "deterministic_evidence_collector",
                            "status": "completed",
                        }
                    ]
                },
                "agentic_answer": {
                    "status": "answered",
                    "summary": "Main answer.",
                },
                "agentic_answer_produced_at": "2026-01-01T00:01:04+00:00",
            },
        },
    ]

    trace_path.write_text(
        "\n".join(json.dumps(record) for record in records) + "\n",
        encoding="utf-8",
    )

    rows = convert_entrypoint_traces_to_event_log(
        trace_path=trace_path,
        output_path=output_path,
    )
    activities = {row["activity"] for row in rows}

    assert output_path.exists()
    assert "receive_user_question" in activities
    assert "route_question" in activities
    assert "dispatch_to_specialist_policy" in activities
    assert "dispatch_to_main_process_improvement" in activities
    assert "produce_agentic_supervisor_answer" in activities
    assert {row["case_id"] for row in rows} == {
        "entry_specialist_001",
        "entry_main_001",
    }

    with output_path.open("r", encoding="utf-8", newline="") as f:
        csv_rows = list(csv.DictReader(f))

    assert len(csv_rows) == len(rows)
    assert csv_rows[0]["case_id"].startswith("entry_")


def test_log_entrypoint_run_writes_jsonl(tmp_path):
    path = tmp_path / "process_improvement_entrypoint_runs.jsonl"

    log_entrypoint_run(
        entry_trace_id="entry_test_001",
        user_input="Only policy.",
        route_decision=RouteDecision(
            route="specialist_handoff",
            specialist_type="policy",
            reason="Policy-only request.",
        ),
        routed_result={
            "mode": "specialist_handoff",
            "selected_specialist": "policy",
        },
        started_at="2026-01-01T00:00:00+00:00",
        route_decided_at="2026-01-01T00:00:01+00:00",
        route_execution_started_at="2026-01-01T00:00:02+00:00",
        completed_at="2026-01-01T00:00:03+00:00",
        path=path,
    )

    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1

    record = json.loads(lines[0])
    assert record["event_type"] == "process_improvement_entrypoint_run"
    assert record["entry_trace_id"] == "entry_test_001"
    assert record["route_decision"]["route"] == "specialist_handoff"
    assert record["routed_result"]["mode"] == "specialist_handoff"
