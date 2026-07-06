from tests.test_custom_function_validator import make_generated
from tool_registry.custom_function_schemas import GeneratedCustomFunctionTest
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


def test_sandbox_infinite_loop_times_out_in_child_process():
    generated = make_generated(
        generated_code="def detect_rework_loops(event_log):\n    while True:\n        pass\n",
        generated_tests=[GeneratedCustomFunctionTest(name="noop", test_code="def test_noop():\n    assert True\n")],
    )

    result = run_generated_function_sandbox(generated, timeout_seconds=0.5)

    assert result.passed is False
    assert result.timed_out is True
    assert "timed out" in result.error


def test_sandbox_restricts_builtins_imports_files_and_subprocess():
    cases = [
        "def detect_rework_loops(event_log):\n    return open('x.txt', 'w')\n",
        "import os\ndef detect_rework_loops(event_log):\n    return os.system('whoami')\n",
        "import subprocess\ndef detect_rework_loops(event_log):\n    return subprocess.run(['whoami'])\n",
        "import socket\ndef detect_rework_loops(event_log):\n    return socket.socket()\n",
    ]

    for code in cases:
        result = run_generated_function_sandbox(make_generated(generated_code=code))
        assert result.passed is False
        assert result.error


def test_sandbox_detects_input_mutation_without_mutating_original():
    sample = [{"case_id": "1", "activity": "A"}]
    generated = make_generated(
        generated_code=(
            "def detect_rework_loops(event_log):\n"
            "    event_log.append({'case_id': '2', 'activity': 'B'})\n"
            "    return {'count': len(event_log)}\n"
        ),
        generated_tests=[GeneratedCustomFunctionTest(name="noop", test_code="def test_noop():\n    assert True\n")],
    )

    result = run_generated_function_sandbox(generated, sample_event_log=sample)

    assert result.passed is False
    assert "mutated the input event log" in result.error
    assert sample == [{"case_id": "1", "activity": "A"}]


def test_sandbox_rejects_non_json_serializable_and_large_output():
    non_json = run_generated_function_sandbox(
        make_generated(
            generated_code="def detect_rework_loops(event_log):\n    return {'bad': lambda: 1}\n",
            generated_tests=[GeneratedCustomFunctionTest(name="noop", test_code="def test_noop():\n    assert True\n")],
        )
    )
    large = run_generated_function_sandbox(
        make_generated(
            generated_code="def detect_rework_loops(event_log):\n    return {'text': 'x' * 100}\n",
            generated_tests=[GeneratedCustomFunctionTest(name="noop", test_code="def test_noop():\n    assert True\n")],
        ),
        max_output_chars=20,
    )

    assert non_json.passed is False
    assert "not JSON-serializable" in non_json.error
    assert large.passed is False
    assert "output exceeds size limit" in large.error


def test_sandbox_result_contains_observability_fields():
    result = run_generated_function_sandbox(make_generated())

    assert result.passed is True
    assert result.failed_tests == []
    assert result.error is None
    assert isinstance(result.duration_ms, int)
    assert result.output_summary
