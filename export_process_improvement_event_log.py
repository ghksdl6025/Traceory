"""Export current entrypoint traces to the unified process improvement event log."""

from orchestration.trace_to_event_log import convert_entrypoint_traces_to_event_log


if __name__ == "__main__":
    rows = convert_entrypoint_traces_to_event_log()
    print(f"Exported {len(rows)} events to the event log.")
