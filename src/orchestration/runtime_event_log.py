from __future__ import annotations

import csv
import html
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from time import perf_counter
from typing import Any, Callable, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


RUNTIME_EVENT_CSV_FIELDS = [
    "case_id", "trace_id", "event_id", "parent_event_id", "timestamp",
    "activity", "lifecycle_transition", "actor", "status", "route",
    "agent_name", "tool_name", "evidence_type", "approval_id", "proposal_id",
    "duration_ms", "input_summary", "output_summary", "error", "metadata_json",
]

class RuntimeEventStatus(str, Enum):
    STARTED = "started"
    COMPLETED = "completed"
    SKIPPED = "skipped"
    FAILED = "failed"
    PENDING = "pending"


RuntimeStatusLiteral = Literal["started", "completed", "skipped", "failed", "pending"]


class RuntimeTraceEvent(BaseModel):
    trace_id: str
    case_id: str
    event_id: str
    parent_event_id: str | None = None
    timestamp: str
    activity: str
    lifecycle_transition: str
    actor: str
    status: RuntimeStatusLiteral
    user_input: str | None = None
    route: str | None = None
    agent_name: str | None = None
    tool_name: str | None = None
    evidence_type: str | None = None
    approval_id: str | None = None
    proposal_id: str | None = None
    input_summary: str | None = None
    output_summary: str | None = None
    duration_ms: int | None = None
    error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RuntimeEventLogger:
    def __init__(
        self,
        trace_id: str | None = None,
        case_id: str | None = None,
        event_sink: Callable[[RuntimeTraceEvent], None] | None = None,
    ) -> None:
        self.trace_id = trace_id or f"runtime_{uuid4().hex[:8]}"
        self.case_id = case_id or self.trace_id
        self.event_sink = event_sink
        self.events: list[RuntimeTraceEvent] = []
        self._starts: dict[str, float] = {}

    def started(self, activity: str, **kwargs: Any) -> RuntimeTraceEvent:
        event = self.record(activity=activity, status=RuntimeEventStatus.STARTED, **kwargs)
        self._starts[event.event_id] = perf_counter()
        return event

    def completed(self, activity: str, parent_event_id: str | None = None, **kwargs: Any) -> RuntimeTraceEvent:
        return self.record(
            activity=activity,
            status=RuntimeEventStatus.COMPLETED,
            parent_event_id=parent_event_id,
            duration_ms=self._duration(parent_event_id, kwargs.pop("duration_ms", None)),
            **kwargs,
        )

    def failed(self, activity: str, error: str, parent_event_id: str | None = None, **kwargs: Any) -> RuntimeTraceEvent:
        return self.record(
            activity=activity,
            status=RuntimeEventStatus.FAILED,
            parent_event_id=parent_event_id,
            error=error,
            duration_ms=self._duration(parent_event_id, kwargs.pop("duration_ms", None)),
            **kwargs,
        )

    def skipped(self, activity: str, parent_event_id: str | None = None, **kwargs: Any) -> RuntimeTraceEvent:
        return self.record(activity=activity, status=RuntimeEventStatus.SKIPPED, parent_event_id=parent_event_id, **kwargs)

    def pending(self, activity: str, parent_event_id: str | None = None, **kwargs: Any) -> RuntimeTraceEvent:
        return self.record(activity=activity, status=RuntimeEventStatus.PENDING, parent_event_id=parent_event_id, **kwargs)

    def record(
        self,
        *,
        activity: str,
        status: RuntimeEventStatus | RuntimeStatusLiteral,
        actor: str = "runtime",
        parent_event_id: str | None = None,
        **kwargs: Any,
    ) -> RuntimeTraceEvent:
        status_value = status.value if isinstance(status, RuntimeEventStatus) else status
        event = RuntimeTraceEvent(
            trace_id=self.trace_id,
            case_id=self.case_id,
            event_id=f"evt_{len(self.events) + 1:04d}",
            parent_event_id=parent_event_id,
            timestamp=datetime.now(timezone.utc).isoformat(),
            activity=activity,
            lifecycle_transition="start" if status_value == "started" else "complete",
            actor=actor,
            status=status_value,
            **kwargs,
        )
        self.events.append(event)
        if self.event_sink is not None:
            self.event_sink(event)
        return event

    def write_jsonl(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as f:
            for event in self.events:
                f.write(json.dumps(event.model_dump(mode="json"), ensure_ascii=False, default=str) + "\n")

    def write_csv(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=RUNTIME_EVENT_CSV_FIELDS)
            writer.writeheader()
            for event in self.events:
                row = event.model_dump(mode="json")
                row["metadata_json"] = json.dumps(row.pop("metadata", {}), ensure_ascii=False, separators=(",", ":"))
                writer.writerow({key: row.get(key) for key in RUNTIME_EVENT_CSV_FIELDS})

    def write_activity_summary_csv(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        groups: dict[str, list[RuntimeTraceEvent]] = defaultdict(list)
        for event in self.events:
            groups[event.activity].append(event)

        with path.open("w", newline="", encoding="utf-8") as f:
            fieldnames = [
                "activity", "count", "completed_count", "failed_count", "skipped_count",
                "pending_count", "avg_duration_ms", "tools_used", "agents_used", "evidence_types",
            ]
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for activity, events in groups.items():
                counts = Counter(event.status for event in events)
                durations = [event.duration_ms for event in events if event.duration_ms is not None]
                writer.writerow(
                    {
                        "activity": activity,
                        "count": len(events),
                        "completed_count": counts["completed"],
                        "failed_count": counts["failed"],
                        "skipped_count": counts["skipped"],
                        "pending_count": counts["pending"],
                        "avg_duration_ms": int(sum(durations) / len(durations)) if durations else "",
                        "tools_used": ";".join(sorted({event.tool_name for event in events if event.tool_name})),
                        "agents_used": ";".join(sorted({event.agent_name for event in events if event.agent_name})),
                        "evidence_types": ";".join(sorted({event.evidence_type for event in events if event.evidence_type})),
                    }
                )

    def write_mermaid(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = ["flowchart TD"]
        for event in self.events:
            label = f"{event.activity}<br/>{event.status}"
            lines.append(f'  {event.event_id}["{_escape_mermaid(label)}"]')
        for prev, event in zip(self.events, self.events[1:]):
            parent = event.parent_event_id or prev.event_id
            if parent != event.event_id:
                lines.append(f"  {parent} --> {event.event_id}")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def write_html(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = "\n".join(
            "<tr>"
            f"<td>{html.escape(event.timestamp)}</td>"
            f"<td>{html.escape(event.activity)}</td>"
            f"<td>{html.escape(event.status)}</td>"
            f"<td>{html.escape(event.actor)}</td>"
            f"<td>{html.escape(event.output_summary or '')}</td>"
            "</tr>"
            for event in self.events
        )
        mermaid = "\n".join(["flowchart TD"] + [f'  {event.event_id}["{_escape_mermaid(event.activity)}"]' for event in self.events])
        path.write_text(
            "<!doctype html><meta charset='utf-8'><title>Runtime Trace</title>"
            "<style>body{font-family:Arial,sans-serif}table{border-collapse:collapse;width:100%}"
            "td,th{border:1px solid #ddd;padding:6px}th{background:#f4f4f4}</style>"
            f"<h1>Runtime Trace {html.escape(self.trace_id)}</h1>"
            f"<pre>{html.escape(mermaid)}</pre>"
            "<table><thead><tr><th>Timestamp</th><th>Activity</th><th>Status</th>"
            "<th>Actor</th><th>Output</th></tr></thead><tbody>"
            f"{rows}</tbody></table>",
            encoding="utf-8",
        )

    def write_all(self, directory: Path) -> dict[str, str]:
        trace_dir = directory / self.trace_id
        files = {
            "jsonl": trace_dir / "runtime_events.jsonl",
            "csv": trace_dir / "runtime_events.csv",
            "activity_summary_csv": trace_dir / "activity_summary.csv",
            "mermaid": trace_dir / "runtime_trace.mmd",
            "html": trace_dir / "runtime_trace.html",
        }
        self.write_jsonl(files["jsonl"])
        self.write_csv(files["csv"])
        self.write_activity_summary_csv(files["activity_summary_csv"])
        self.write_mermaid(files["mermaid"])
        self.write_html(files["html"])
        exported = {key: str(path) for key, path in files.items()}
        try:
            from orchestration.event_log_visualization import write_process_visualization

            exported.update(
                {
                    f"process_model_{key}": value
                    for key, value in write_process_visualization(
                        files["csv"],
                        trace_dir,
                        prefix="runtime_process_model",
                    ).items()
                }
            )
        except Exception as exc:
            diagnostics = trace_dir / "runtime_process_model_diagnostics.txt"
            diagnostics.write_text(
                f"Process visualization was not generated: {type(exc).__name__}: {exc}",
                encoding="utf-8",
            )
            exported["process_model_diagnostics"] = str(diagnostics)
        return exported

    def _duration(self, parent_event_id: str | None, explicit: int | None) -> int | None:
        if explicit is not None or parent_event_id not in self._starts:
            return explicit
        return int((perf_counter() - self._starts[parent_event_id]) * 1000)


def _escape_mermaid(value: str) -> str:
    return value.replace('"', "'").replace("\n", " ")


def export_runtime_event_log(
    traces_dir: Path = Path("logs/runtime_traces"),
    output_path: Path = Path("logs/runtime_event_log.csv"),
) -> list[dict[str, str]]:
    """Merge per-runtime event CSVs into one analysis CSV."""
    rows: list[dict[str, str]] = []
    for csv_path in sorted(traces_dir.glob("runtime_*/runtime_events.csv")):
        with csv_path.open(newline="", encoding="utf-8") as f:
            rows.extend(csv.DictReader(f))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=RUNTIME_EVENT_CSV_FIELDS)
        writer.writeheader()
        writer.writerows({key: row.get(key, "") for key in RUNTIME_EVENT_CSV_FIELDS} for row in rows)

    return rows
