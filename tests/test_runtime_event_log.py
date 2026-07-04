import csv
import json

from orchestration.runtime_event_log import RuntimeEventLogger


def test_runtime_event_logger_records_events_and_exports(tmp_path):
    logger = RuntimeEventLogger(trace_id="trace-test")
    started = logger.started("Runtime started", user_input="hello")
    logger.completed("Runtime completed", parent_event_id=started.event_id, tool_name="demo_tool")

    assert logger.events[0].trace_id == "trace-test"
    assert logger.events[0].case_id == "trace-test"
    assert logger.events[0].lifecycle_transition == "start"
    assert logger.events[1].lifecycle_transition == "complete"

    jsonl_path = tmp_path / "runtime_events.jsonl"
    csv_path = tmp_path / "runtime_events.csv"
    summary_path = tmp_path / "activity_summary.csv"
    mermaid_path = tmp_path / "runtime_trace.mmd"
    html_path = tmp_path / "runtime_trace.html"

    logger.write_jsonl(jsonl_path)
    logger.write_csv(csv_path)
    logger.write_activity_summary_csv(summary_path)
    logger.write_mermaid(mermaid_path)
    logger.write_html(html_path)

    first_json = json.loads(jsonl_path.read_text(encoding="utf-8").splitlines()[0])
    assert first_json["activity"] == "Runtime started"

    with csv_path.open(encoding="utf-8") as f:
        row = next(csv.DictReader(f))
    for column in ["case_id", "activity", "timestamp", "lifecycle_transition"]:
        assert column in row

    assert "Runtime completed" in summary_path.read_text(encoding="utf-8")
    assert "flowchart TD" in mermaid_path.read_text(encoding="utf-8")
    assert "Runtime Trace" in html_path.read_text(encoding="utf-8")


def test_runtime_event_logger_write_all(tmp_path):
    logger = RuntimeEventLogger(trace_id="trace-all")
    logger.completed("Runtime completed")

    files = logger.write_all(tmp_path)

    assert set(files) == {"jsonl", "csv", "activity_summary_csv", "mermaid", "html"}
    assert all((tmp_path / "trace-all" / name).exists() for name in [
        "runtime_events.jsonl",
        "runtime_events.csv",
        "activity_summary.csv",
        "runtime_trace.mmd",
        "runtime_trace.html",
    ])
