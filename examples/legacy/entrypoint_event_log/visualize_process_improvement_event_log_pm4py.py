from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from orchestration.event_log_visualization import (
    analyze_event_log_summary,
    load_event_log_csv,
    prepare_pm4py_event_log,
    write_process_visualization,
)


EVENT_LOG_PATH = Path("logs") / "process_improvement_event_log.csv"
OUTPUT_DIR = Path("logs") / "visualizations"


def load_event_log():
    """Load the unified process improvement event log for PM4Py visualizations."""
    if not EVENT_LOG_PATH.exists():
        raise FileNotFoundError(
            f"{EVENT_LOG_PATH} not found. Run: python examples/legacy/entrypoint_event_log/export_process_improvement_event_log.py"
        )
    return prepare_pm4py_event_log(load_event_log_csv(EVENT_LOG_PATH))


def main() -> None:
    """Generate PM4Py visualizations for the current unified event log."""
    try:
        df = load_event_log()
    except FileNotFoundError as exc:
        print(exc)
        return

    summary = analyze_event_log_summary(EVENT_LOG_PATH)

    print("Loaded event log")
    print(f"Events: {summary['events']}")
    print(f"Cases: {summary['cases']}")
    print(f"Activities: {summary['activities']}")

    files = write_process_visualization(
        EVENT_LOG_PATH,
        OUTPUT_DIR,
        prefix="agent_execution_dfg",
    )
    for path in files.values():
        print(f"Saved visualization to: {path}")


if __name__ == "__main__":
    main()
