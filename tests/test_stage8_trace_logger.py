import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from orchestration.trace_logger import log_multi_agent_run


def test_log_multi_agent_run_writes_jsonl(tmp_path):
    path = tmp_path / "multi_agent_traces.jsonl"

    log_multi_agent_run(
        trace_id="trace_test_001",
        user_input="The shipment step seems delayed.",
        evidence_policy={"needs_event_log": True, "needs_documentation": True},
        tool_plan={"recommended_tools": ["get_average_waiting_times"]},
        collected_evidence={"average_waiting_times": {"A -> B": 10}},
        deterministic_trace_events=[
            {
                "agent_name": "process_analyst_agent",
                "activity": "analyze_process_evidence",
                "status": "completed",
            }
        ],
        final_answer={
            "status": "answered",
            "summary": "Test answer.",
            "execution_trace_id": "trace_test_001",
        },
        path=path,
    )

    assert path.exists()

    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1

    record = json.loads(lines[0])

    assert record["trace_id"] == "trace_test_001"
    assert record["user_input"] == "The shipment step seems delayed."
    assert record["evidence_policy"]["needs_event_log"] is True
    assert record["final_answer"]["status"] == "answered"