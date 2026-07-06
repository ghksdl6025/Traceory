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
