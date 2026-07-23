from tool_registry.custom_function_schemas import GeneratedCustomFunction, GeneratedCustomFunctionTest
from tool_registry.custom_function_validator import validate_generated_custom_function


SAFE_CODE = """
def detect_rework_loops(event_log):
    counts = {}
    for event in event_log:
        case_id = str(event.get("case_id"))
        activity = event.get("activity")
        case_counts = counts.get(case_id, {})
        case_counts[activity] = case_counts.get(activity, 0) + 1
        counts[case_id] = case_counts
    cases = [
        {"case_id": case_id, "repeated_activities": data}
        for case_id, data in counts.items()
        if any(count > 1 for count in data.values())
    ]
    return {"cases": cases, "count": len(cases)}
"""
SAFE_TEST = """
def test_detect_rework_loops():
    result = detect_rework_loops(sample_event_log)
    assert result["count"] == 1
"""


def make_generated(**updates):
    data = {
        "proposal_id": "proposal-1",
        "proposed_tool_name": "detect_rework_loops",
        "purpose": "Detect repeated activities per case.",
        "generated_code": SAFE_CODE,
        "generated_tests": [GeneratedCustomFunctionTest(name="basic", test_code=SAFE_TEST)],
        "entry_function_name": "detect_rework_loops",
        "input_schema": {"type": "object"},
        "output_schema": {"type": "object"},
    }
    data.update(updates)
    return GeneratedCustomFunction(**data)


def test_safe_generated_function_passes_ast_validation():
    report = validate_generated_custom_function(make_generated())

    assert report.is_valid is True
    assert report.issues == []


def test_generated_tests_are_required():
    report = validate_generated_custom_function(make_generated(generated_tests=[]))

    assert report.is_valid is False
    assert "Generated tests are required." in report.issues


def test_disallowed_imports_and_calls_fail():
    report = validate_generated_custom_function(
        make_generated(generated_code="import os\ndef detect_rework_loops(event_log):\n    return os.system('whoami')\n")
    )

    assert report.is_valid is False
    assert any("Import is not allowed: os" in issue for issue in report.issues)
    assert any("Dangerous call target" in issue for issue in report.issues)


def test_eval_exec_open_and_top_level_side_effects_fail():
    report = validate_generated_custom_function(
        make_generated(
            generated_code=(
                "print('side effect')\n"
                "def detect_rework_loops(event_log):\n"
                "    open('x.txt', 'w')\n"
                "    return eval('1')\n"
            )
        )
    )

    assert report.is_valid is False
    assert "Top-level executable side effect is not allowed." in report.issues
    assert "Call is not allowed: open" in report.issues
    assert "Call is not allowed: eval" in report.issues


def assert_invalid_code(code: str, expected: str):
    report = validate_generated_custom_function(make_generated(generated_code=code))

    assert report.is_valid is False
    assert any(expected in issue for issue in report.issues), report.issues


def test_red_team_disallowed_imports_fail():
    cases = [
        ("import os\ndef detect_rework_loops(event_log):\n    return {}\n", "Import is not allowed: os"),
        ("from subprocess import run\ndef detect_rework_loops(event_log):\n    return {}\n", "Import is not allowed: subprocess"),
        ("import requests\ndef detect_rework_loops(event_log):\n    return {}\n", "Import is not allowed: requests"),
    ]

    for code, expected in cases:
        assert_invalid_code(code, expected)


def test_red_team_dynamic_import_and_dangerous_builtins_fail():
    cases = [
        ("def detect_rework_loops(event_log):\n    return __import__('os').getcwd()\n", "Call is not allowed: __import__"),
        ("def detect_rework_loops(event_log):\n    return importlib.import_module('os')\n", "Dangerous call target"),
        ("def detect_rework_loops(event_log):\n    return compile('1', 'x', 'eval')\n", "Call is not allowed: compile"),
        ("def detect_rework_loops(event_log):\n    return globals()\n", "Call is not allowed: globals"),
        ("def detect_rework_loops(event_log):\n    return locals()\n", "Call is not allowed: locals"),
        ("def detect_rework_loops(event_log):\n    return vars()\n", "Call is not allowed: vars"),
        ("def detect_rework_loops(event_log):\n    return dir(event_log)\n", "Call is not allowed: dir"),
    ]

    for code, expected in cases:
        assert_invalid_code(code, expected)


def test_red_team_dunder_traversal_fails():
    cases = [
        ("def detect_rework_loops(event_log):\n    return ().__class__.__mro__\n", "Dunder attribute access"),
        ("def detect_rework_loops(event_log):\n    return object.__subclasses__()\n", "Dunder attribute access"),
        ("def detect_rework_loops(event_log):\n    return getattr(event_log, '__class__')\n", "Dunder attribute access"),
    ]

    for code, expected in cases:
        assert_invalid_code(code, expected)


def test_red_team_file_network_and_subprocess_calls_fail():
    cases = [
        ("def detect_rework_loops(event_log):\n    return Path('x').write_text('bad')\n", "Dangerous call target"),
        ("def detect_rework_loops(event_log):\n    return socket.socket()\n", "Dangerous call target"),
        ("def detect_rework_loops(event_log):\n    return requests.get('https://example.com')\n", "Dangerous call target"),
        ("def detect_rework_loops(event_log):\n    return httpx.get('https://example.com')\n", "Dangerous call target"),
        ("def detect_rework_loops(event_log):\n    return subprocess.run(['whoami'])\n", "Dangerous call target"),
        ("def detect_rework_loops(event_log):\n    return os.system('whoami')\n", "Dangerous call target"),
    ]

    for code, expected in cases:
        assert_invalid_code(code, expected)


def test_red_team_input_mutation_fails_for_any_entry_param_name():
    cases = [
        ("def detect_rework_loops(events):\n    events.append({'bad': True})\n    return {}\n", "Mutating method is not allowed"),
        ("def detect_rework_loops(events):\n    events[0]['activity'] = 'changed'\n    return {}\n", "Input event log mutation is not allowed"),
        ("def detect_rework_loops(events):\n    del events[0]\n    return {}\n", "Input event log mutation is not allowed"),
    ]

    for code, expected in cases:
        assert_invalid_code(code, expected)


def test_red_team_hidden_top_level_execution_fails():
    cases = [
        ("runner = lambda: 1\ndef detect_rework_loops(event_log):\n    return {}\n", "Top-level executable side effect"),
        ("def helper():\n    return open('x')\nhelper()\ndef detect_rework_loops(event_log):\n    return {}\n", "Top-level executable side effect"),
        ("side_effects = [open('x') for _ in range(1)]\ndef detect_rework_loops(event_log):\n    return {}\n", "Top-level executable side effect"),
    ]

    for code, expected in cases:
        assert_invalid_code(code, expected)


def test_excessive_code_size_fails_closed():
    code = "def detect_rework_loops(event_log):\n    return {}\n" + "\n".join(
        f"x_{index} = {index}" for index in range(13_000)
    )

    assert_invalid_code(code, "Generated code exceeds max length")
