import pytest

from tool_registry.registry import ToolRegistry
from tool_registry.schemas import (
    ApprovalRequirement,
    EvidenceType,
    ToolSafetyLevel,
    ToolSpec,
)
from tool_registry.process_analysis_registry import build_process_analysis_tool_registry
from tools.event_log_tools import (
    detect_rework_loops_core,
    get_activity_statistics_core,
    get_average_waiting_times_core,
    get_case_durations_core,
)


def test_registry_lists_registered_tools():
    registry = build_process_analysis_tool_registry()

    tool_names = {tool.name for tool in registry.list_tools()}

    assert "find_transitions_by_keyword" in tool_names
    assert "get_activity_statistics" in tool_names
    assert "detect_repeated_activities" in tool_names
    assert "get_average_waiting_times" in tool_names
    assert "get_case_durations" in tool_names
    assert "get_transition_waiting_times" in tool_names


def test_unknown_tool_is_rejected():
    registry = ToolRegistry()

    record = registry.call_tool("not_registered", {"x": 1})

    assert record.status == "rejected"
    assert record.tool_name == "not_registered"
    assert "not registered" in record.error


def test_disabled_tool_is_rejected():
    registry = ToolRegistry()

    spec = ToolSpec(
        name="disabled_tool",
        description="A disabled test tool.",
        input_schema={"type": "object", "properties": {}, "required": []},
        output_schema={"type": "object"},
        is_enabled=False,
    )

    registry.register(spec, lambda: {"ok": True})

    record = registry.call_tool("disabled_tool", {})

    assert record.status == "rejected"
    assert "disabled" in record.error


def test_duplicate_registration_raises_value_error():
    registry = ToolRegistry()

    spec = ToolSpec(
        name="same_tool",
        description="A test tool.",
        input_schema={"type": "object", "properties": {}, "required": []},
        output_schema={"type": "object"},
    )

    registry.register(spec, lambda: {"ok": True})

    with pytest.raises(ValueError):
        registry.register(spec, lambda: {"ok": False})


def test_known_tool_dispatches_with_arguments():
    registry = ToolRegistry()

    spec = ToolSpec(
        name="add_numbers",
        description="Add two numbers.",
        input_schema={
            "type": "object",
            "properties": {
                "a": {"type": "number"},
                "b": {"type": "number"},
            },
            "required": ["a", "b"],
        },
        output_schema={"type": "object"},
    )

    registry.register(spec, lambda a, b: {"sum": a + b})

    record = registry.call_tool("add_numbers", {"a": 2, "b": 3})

    assert record.status == "succeeded"
    assert record.result == {"sum": 5}


def test_process_analysis_tools_are_read_only_event_log_tools():
    registry = build_process_analysis_tool_registry()

    for spec in registry.list_tools():
        assert EvidenceType.EVENT_LOG in spec.required_evidence
        assert spec.approval_requirement == ApprovalRequirement.NONE
        assert spec.safety_level == ToolSafetyLevel.READ_ONLY
        assert any("Read-only" in constraint for constraint in spec.safety_constraints)
        assert any("Does not execute business actions" in constraint for constraint in spec.safety_constraints)
        assert any("Does not modify source event logs" in constraint for constraint in spec.safety_constraints)


def test_process_analysis_tools_accept_uploaded_log_column_names():
    event_log_path = "data/sample_log2.csv"

    waiting_times = get_average_waiting_times_core(event_log_path=event_log_path)
    case_durations = get_case_durations_core(event_log_path=event_log_path)

    assert waiting_times
    assert case_durations
    assert all("transition" in row for row in waiting_times)
    assert all("waiting_hours" in row for row in waiting_times)
    assert all("case_id" in row for row in case_durations)


def test_activity_statistics_accept_uploaded_log_column_names():
    stats = get_activity_statistics_core(event_log_path="data/sample_log2.csv")

    assert stats
    assert "activity" in stats[0]
    assert "count" in stats[0]


def test_rework_loop_tool_accepts_uploaded_log_column_names():
    loops = detect_rework_loops_core(event_log_path="data/sample_log2.csv")

    assert loops
    assert loops[0]["case_id"]
    assert loops[0]["repeated_activities"]
    assert loops[0]["repeat_count"] > 0


def test_process_tools_accept_complete_timestamp_column():
    waiting_times = get_average_waiting_times_core(event_log_path="data/sample_log3.csv")

    assert waiting_times
    assert all(row["waiting_hours"] >= 0 for row in waiting_times)
