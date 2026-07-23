import pytest

from tests.test_custom_function_validator import make_generated
from tool_registry.custom_analysis_registry import CustomAnalysisRegistry
from tool_registry.custom_function_sandbox import load_generated_function, run_generated_function_sandbox
from tool_registry.custom_function_schemas import GeneratedCustomFunctionTest, RegisteredCustomAnalysisTool
from tool_registry.custom_function_validator import validate_generated_custom_function


def make_registration(**updates):
    data = {
        "proposal_id": "proposal-1",
        "name": "detect_rework_loops",
        "description": "Detect repeated activities per case.",
        "entry_function_name": "detect_rework_loops",
        "input_schema": {"type": "object"},
        "output_schema": {"type": "object"},
    }
    data.update(updates)
    return RegisteredCustomAnalysisTool(**data)


def test_registry_accepts_only_valid_sandboxed_readonly_functions():
    generated = make_generated()
    validation = validate_generated_custom_function(generated)
    sandbox = run_generated_function_sandbox(generated)
    registry = CustomAnalysisRegistry()

    registry.register(
        make_registration(),
        load_generated_function(generated),
        validation_report=validation,
        sandbox_result=sandbox,
    )

    assert registry.list_tools()[0].name == "detect_rework_loops"
    result = registry.call_tool("detect_rework_loops", [
        {"case_id": "1", "activity": "A"},
        {"case_id": "1", "activity": "A"},
    ])
    assert result.executed_once is True
    assert result.execution_result["count"] == 1


def test_registry_rejects_business_action_capable_tools():
    generated = make_generated()
    validation = validate_generated_custom_function(generated)
    sandbox = run_generated_function_sandbox(generated)
    registry = CustomAnalysisRegistry()

    with pytest.raises(ValueError):
        registry.register(
            make_registration(business_action_capable=True),
            load_generated_function(generated),
            validation_report=validation,
            sandbox_result=sandbox,
        )


def test_registry_rejects_network_file_or_mutating_tools():
    generated = make_generated()
    validation = validate_generated_custom_function(generated)
    sandbox = run_generated_function_sandbox(generated)
    registry = CustomAnalysisRegistry()

    with pytest.raises(ValueError):
        registry.register(
            make_registration(network_access_required=True),
            load_generated_function(generated),
            validation_report=validation,
            sandbox_result=sandbox,
        )

    with pytest.raises(ValueError):
        registry.register(
            make_registration(file_write_required=True),
            load_generated_function(generated),
            validation_report=validation,
            sandbox_result=sandbox,
        )

    with pytest.raises(ValueError):
        registry.register(
            make_registration(modifies_event_log=True),
            load_generated_function(generated),
            validation_report=validation,
            sandbox_result=sandbox,
        )


def test_registry_rejects_failed_validation_or_sandbox_and_duplicates():
    generated = make_generated()
    validation = validate_generated_custom_function(make_generated(generated_tests=[]))
    sandbox = run_generated_function_sandbox(generated)
    registry = CustomAnalysisRegistry()

    with pytest.raises(ValueError):
        registry.register(
            make_registration(),
            load_generated_function(generated),
            validation_report=validation,
            sandbox_result=sandbox,
        )

    with pytest.raises(ValueError):
        CustomAnalysisRegistry().register(
            make_registration(),
            lambda event_log: {},
            validation_report=validation,
            sandbox_result=sandbox,
        )

    validation = validate_generated_custom_function(generated)
    sandbox = run_generated_function_sandbox(make_generated(generated_code="def detect_rework_loops(event_log):\n    raise ValueError('bad')\n"))
    with pytest.raises(ValueError):
        registry.register(
            make_registration(),
            load_generated_function(generated),
            validation_report=validation,
            sandbox_result=sandbox,
        )

    sandbox = run_generated_function_sandbox(generated)
    registry.register(
        make_registration(),
        load_generated_function(generated),
        validation_report=validation,
        sandbox_result=sandbox,
    )
    with pytest.raises(ValueError):
        registry.register(
            make_registration(),
            load_generated_function(generated),
            validation_report=validation,
            sandbox_result=sandbox,
        )


def test_registry_disable_prevents_execution_and_failure_is_audited():
    generated = make_generated()
    validation = validate_generated_custom_function(generated)
    sandbox = run_generated_function_sandbox(generated)
    registry = CustomAnalysisRegistry()
    registry.register(
        make_registration(),
        load_generated_function(generated),
        validation_report=validation,
        sandbox_result=sandbox,
    )

    registry.disable("detect_rework_loops")
    disabled = registry.call_tool("detect_rework_loops", [])

    assert disabled.executed_once is False
    assert disabled.error
    assert registry.list_tools() == []
    assert any(event["activity"] == "disabled" for event in registry.audit_events)


def test_registry_failed_execution_does_not_corrupt_state():
    registry = CustomAnalysisRegistry()
    generated = make_generated(
        generated_code=(
            "def detect_rework_loops(event_log):\n"
            "    if not event_log:\n"
            "        return {'bad': iter([])}\n"
            "    return {'count': len(event_log)}\n"
        ),
        generated_tests=[GeneratedCustomFunctionTest(name="noop", test_code="def test_noop():\n    assert True\n")],
    )
    validation = validate_generated_custom_function(generated)
    sandbox = run_generated_function_sandbox(generated)
    registry.register(
        make_registration(),
        load_generated_function(generated),
        validation_report=validation,
        sandbox_result=sandbox,
    )

    result = registry.call_tool("detect_rework_loops", [])

    assert result.executed_once is False
    assert result.error
    assert registry.get_spec("detect_rework_loops").is_enabled is True
    assert any(event["activity"] == "execution_failed" for event in registry.audit_events)


def test_registry_execution_timeout_is_isolated_and_audited():
    generated = make_generated(
        generated_code=(
            "def detect_rework_loops(event_log):\n"
            "    if not event_log:\n"
            "        while True:\n"
            "            pass\n"
            "    return {'count': len(event_log)}\n"
        ),
        generated_tests=[GeneratedCustomFunctionTest(name="noop", test_code="def test_noop():\n    assert True\n")],
    )
    validation = validate_generated_custom_function(generated)
    sandbox = run_generated_function_sandbox(generated)
    registry = CustomAnalysisRegistry()
    registry.register(
        make_registration(),
        load_generated_function(generated),
        validation_report=validation,
        sandbox_result=sandbox,
    )

    result = registry.call_tool("detect_rework_loops", [], timeout_seconds=0.5)

    assert result.executed_once is False
    assert result.timed_out is True
    assert registry.get_spec("detect_rework_loops").is_enabled is True
    audit = registry.audit_events[-1]
    assert audit["activity"] == "execution_failed"
    assert audit["timed_out"] is True
    assert isinstance(audit["duration_ms"], int)
