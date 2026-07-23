import argparse
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from orchestration.event_log_visualization import (
    analyze_event_log_summary,
    write_process_visualization,
)


EVENT_LOG_PATH = Path("logs/runtime_event_log.csv")
OUTPUT_DIR = Path("logs/runtime_event_log_visualizations")


def main() -> None:
    argparse.ArgumentParser(
        description="Create runtime event-log DFG visualizations."
    ).parse_args()

    if not EVENT_LOG_PATH.exists():
        raise SystemExit("Run first: python src/scripts/export_runtime_event_log.py")

    summary = analyze_event_log_summary(EVENT_LOG_PATH)
    print(f"Events: {summary['events']}")
    print(f"Cases: {summary['cases']}")
    print(f"Activities: {summary['activities']}")

    files = write_process_visualization(
        EVENT_LOG_PATH,
        OUTPUT_DIR,
        prefix="runtime_event_log",
    )
    for path in files.values():
        print(f"Saved visualization to: {path}")


if __name__ == "__main__":
    main()
