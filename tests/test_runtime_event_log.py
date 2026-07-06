import csv
import json

from orchestration.runtime_event_log import RuntimeEventLogger, export_runtime_event_log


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

    assert {"jsonl", "csv", "activity_summary_csv", "mermaid", "html"} <= set(files)
    assert all((tmp_path / "trace-all" / name).exists() for name in [
        "runtime_events.jsonl",
        "runtime_events.csv",
        "activity_summary.csv",
        "runtime_trace.mmd",
        "runtime_trace.html",
    ])


def test_export_runtime_event_log_merges_runtime_csvs(tmp_path):
    first = RuntimeEventLogger(trace_id="runtime_a")
    first.completed("Runtime completed")
    first.write_csv(tmp_path / "runtime_a" / "runtime_events.csv")

    second = RuntimeEventLogger(trace_id="runtime_b")
    second.completed("Runtime completed")
    second.write_csv(tmp_path / "runtime_b" / "runtime_events.csv")

    output_path = tmp_path / "runtime_event_log.csv"
    rows = export_runtime_event_log(tmp_path, output_path)

    assert len(rows) == 2
    assert output_path.exists()
    assert {row["case_id"] for row in rows} == {"runtime_a", "runtime_b"}
