import csv

from orchestration.event_log_visualization import (
    analyze_event_log_summary,
    load_event_log_csv,
)


def test_runtime_events_csv_can_be_loaded_for_process_visualization(tmp_path):
    path = tmp_path / "runtime_events.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "case_id",
                "trace_id",
                "event_id",
                "parent_event_id",
                "timestamp",
                "activity",
                "lifecycle_transition",
                "actor",
                "status",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "case_id": "case-1",
                "trace_id": "case-1",
                "event_id": "evt-1",
                "parent_event_id": "",
                "timestamp": "2026-01-01T00:00:00+00:00",
                "activity": "Runtime started",
                "lifecycle_transition": "start",
                "actor": "runtime",
                "status": "started",
            }
        )

    df = load_event_log_csv(path)
    summary = analyze_event_log_summary(path)

    assert {"case_id", "activity", "timestamp", "lifecycle_transition"} <= set(df.columns)
    assert "resource" in df.columns
    assert summary["events"] == 1
    assert summary["cases"] == 1


def test_event_log_visualization_core_imports_without_running_script():
    import orchestration.event_log_visualization as visualization

    assert hasattr(visualization, "write_process_visualization")
