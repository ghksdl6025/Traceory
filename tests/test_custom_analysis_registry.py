import pytest

from tests.test_custom_function_validator import make_generated
from tool_registry.custom_analysis_registry import CustomAnalysisRegistry
from tool_registry.custom_function_sandbox import load_generated_function, run_generated_function_sandbox
from tool_registry.custom_function_schemas import RegisteredCustomAnalysisTool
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
