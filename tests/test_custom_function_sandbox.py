from tests.test_custom_function_validator import make_generated
from tool_registry.custom_function_sandbox import run_generated_function_sandbox


def test_sandbox_runs_safe_function_on_in_memory_event_log():
    result = run_generated_function_sandbox(make_generated())

    assert result.passed is True
    assert result.output_preview["count"] == 1
    assert result.test_results[0]["status"] == "passed"


def test_sandbox_failure_is_captured():
    generated = make_generated(
        generated_tests=[],
        generated_code="def detect_rework_loops(event_log):\n    raise ValueError('boom')\n",
    )

    result = run_generated_function_sandbox(generated)

    assert result.passed is False
    assert "boom" in result.error
