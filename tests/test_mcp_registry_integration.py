import mcp_server.process_mining_server as server

def test_registry_helper_records_successful_tool_call():
    server.clear_process_analysis_tool_call_records()

    result = server._call_process_analysis_tool("get_average_waiting_times", {})
    records = server.get_process_analysis_tool_call_records()

    assert isinstance(result, list)
    assert len(result) > 0
    assert "transition" in result[0]
    assert "waiting_hours" in result[0]
    
    assert len(records) == 1
    assert records[0]["tool_name"] == "get_average_waiting_times"
    assert records[0]["arguments"] == {}
    assert records[0]["status"] == "succeeded"
    assert records[0]["error"] is None


def test_mcp_public_find_transitions_routes_to_registered_tool():
    server.clear_process_analysis_tool_call_records()

    result = server.find_transitions("shipment")
    records = server.get_process_analysis_tool_call_records()

    assert isinstance(result["result"], list)
    assert records[0]["tool_name"] == "find_transitions_by_keyword"
    assert records[0]["arguments"] == {"keyword": "shipment"}
    assert records[0]["status"] == "succeeded"


def test_mcp_public_process_tools_return_fastmcp_result_envelope():
    assert isinstance(server.get_activity_statistics()["result"], list)
    assert isinstance(server.get_average_waiting_times()["result"], list)
    assert isinstance(server.detect_rework_loops()["result"], list)
    assert isinstance(server.get_case_durations()["result"], list)


def test_registry_helper_records_rejected_tool_call():
    server.clear_process_analysis_tool_call_records()

    result = server._call_process_analysis_tool("unknown_tool", {})
    records = server.get_process_analysis_tool_call_records()

    assert result["status"] == "rejected"
    assert len(records) == 1
    assert records[0]["tool_name"] == "unknown_tool"
    assert records[0]["status"] == "rejected"
    assert "not registered" in records[0]["error"]


def test_registry_call_record_clear_helper():
    server.clear_process_analysis_tool_call_records()

    server._call_process_analysis_tool("get_average_waiting_times", {})
    assert len(server.get_process_analysis_tool_call_records()) == 1

    server.clear_process_analysis_tool_call_records()
    assert server.get_process_analysis_tool_call_records() == []
