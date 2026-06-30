"""Export current entrypoint traces to the unified process improvement event log."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from orchestration.process_improvement_event_log import convert_entrypoint_traces_to_event_log


if __name__ == "__main__":
    rows = convert_entrypoint_traces_to_event_log()
    print(f"Exported {len(rows)} events to the event log.")
