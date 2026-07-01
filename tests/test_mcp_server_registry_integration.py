import mcp_server.process_mining_server as server

def test_mcp_server_process_analysis_registry_is_available():
    tool_names = {
        spec.name
        for spec in server.PROCESS_ANALYSIS_TOOL_REGISTRY.list_tools()
    }

    assert "find_transitions_by_keyword" in tool_names
    assert "get_average_waiting_times" in tool_names
    assert "get_transition_waiting_times" in tool_names
    assert "get_case_durations" in tool_names

def test_mcp_server_rejects_unknown_registry_tool():
    result = server._call_process_analysis_tool("unknown_tool", {})

    assert result["status"] == "rejected"
    assert result["tool_name"] == "unknown_tool"
    assert "not registered" in result["error"]
    assert result["result"] is None

