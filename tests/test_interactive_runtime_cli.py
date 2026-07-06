from pathlib import Path
import inspect

import pytest

import orchestration.process_intelligence_runtime as runtime
import scripts.interactive_process_intelligence_runtime as cli
from orchestration.process_intelligence_runtime import (
    ApprovalDecisionPrompt,
    CustomFunctionGenerationDecisionPrompt,
)


class FakeResult:
    def model_dump(self, mode="json"):
        return {
            "final_answer": {"summary": "done", "next_step": "answer_now"},
            "runtime_status": "answered_without_followup",
            "approval_request": None,
            "simulation_executed": False,
            "business_action_executed": False,
            "action_execution_result": None,
            "custom_function_artifact": None,
            "custom_execution_result": None,
            "followup_result": None,
            "exported_files": {"csv": "logs/runtime_traces/fake/runtime_events.csv"},
        }


def inputs(*values):
    items = list(values)

    def read(_prompt):
        return items.pop(0)

    return read


@pytest.mark.asyncio
async def test_interactive_cli_passes_question_and_safe_defaults(monkeypatch):
    calls = {}

    async def fake_runtime(**kwargs):
        calls.update(kwargs)
        return FakeResult()

    monkeypatch.setattr(cli, "run_process_intelligence_runtime", fake_runtime)

    result = await cli.run_interactive(
        input_func=inputs("is approval slow?", "n", "n"),
        print_func=lambda _value: None,
    )

    assert isinstance(result, FakeResult)
    assert calls["user_input"] == "is approval slow?"
    assert calls["web_evidence_provider"] is None
    assert calls["allow_custom_function_generation"] is False
    assert calls["export_trace_dir"] == Path("logs/runtime_traces")


@pytest.mark.asyncio
async def test_interactive_approval_prompt_maps_decisions(monkeypatch):
    decisions = []

    async def fake_runtime(**kwargs):
        decision = kwargs["approval_decision_provider"](
            ApprovalDecisionPrompt(
                user_input="q",
                summary="s",
                proposed_action={"action_type": "create_follow_up_task"},
                risk_assessment={"risk_level": "medium"},
                approval_id="approval-1",
            )
        )
        decisions.append(decision)
        return FakeResult()

    monkeypatch.setattr(cli, "run_process_intelligence_runtime", fake_runtime)

    await cli.run_interactive(
        input_func=inputs("q", "n", "n", "approve"),
        print_func=lambda _value: None,
    )

    assert decisions == ["approve"]


@pytest.mark.asyncio
async def test_interactive_custom_generation_prompt_passes_flags(monkeypatch):
    calls = {}
    decisions = []

    async def fake_runtime(**kwargs):
        calls.update(kwargs)
        decision = kwargs["custom_function_generation_decision_provider"](
            CustomFunctionGenerationDecisionPrompt(
                proposal_id="proposal-1",
                proposed_tool_name="detect_rework",
                purpose="stored",
                safety_limits=["read-only"],
            )
        )
        decisions.append(decision)
        return FakeResult()

    monkeypatch.setattr(cli, "run_process_intelligence_runtime", fake_runtime)

    await cli.run_interactive(
        input_func=inputs("q", "n", "y", "approve"),
        print_func=lambda _value: None,
    )

    assert calls["allow_custom_function_generation"] is True
    assert calls["auto_register_readonly_custom_function"] is True
    assert calls["execute_registered_custom_function_once"] is True
    assert decisions == ["approve"]


def test_invalid_interactive_decision_defaults_to_skip():
    assert cli._ask_decision(inputs("whatever"), "decision: ") == "skip"


def test_core_runtime_does_not_call_input():
    assert "input(" not in inspect.getsource(runtime.run_process_intelligence_runtime)
