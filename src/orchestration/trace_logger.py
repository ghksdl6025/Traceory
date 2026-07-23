from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


TRACE_DIR = Path("logs")
TRACE_PATH = TRACE_DIR / "multi_agent_traces.jsonl"

def to_jsonable(obj: Any) -> Any:
    """Convert Pydantic models and agent SDK objects into JSON-friendly data."""
    if obj is None:
        return None

    if isinstance(obj, dict):
        return {key: to_jsonable(value) for key, value in obj.items()}
    
    if isinstance(obj, type):
        return str(obj)
    
    if isinstance(obj, list):
        return [to_jsonable(item) for item in obj]

    if isinstance(obj, tuple):
        return [to_jsonable(item) for item in obj]
    
    if hasattr(obj, "model_dump"):
        try:
            return to_jsonable(obj.model_dump())
        except TypeError:
            return str(obj)

    if hasattr(obj, "dict"):
        try:
            return to_jsonable(obj.dict())
        except TypeError:
            return str(obj)

    if hasattr(obj, "__dict__"):
        return {
            key: to_jsonable(value)
            for key, value in vars(obj).items()
            if not key.startswith("_")
        }

    return obj


def utc_now_iso() -> str:
    """Return the current UTC time in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat()


def append_jsonl(record: Dict[str, Any], path: Path = TRACE_PATH) -> None:
    """Append one JSON-serializable record to a JSONL file."""
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(to_jsonable(record), ensure_ascii=False, default=str))
        f.write("\n")


def log_multi_agent_run(
    trace_id: str,
    user_input: str,
    evidence_policy: Dict[str, Any],
    tool_plan: Dict[str, Any],
    collected_evidence: Dict[str, Any],
    deterministic_trace_events: List[Any],
    final_answer: Any,
    path: Path = TRACE_PATH,
) -> None:
    """Log one full main process-improvement run."""
    record = {
        "timestamp": utc_now_iso(),
        "trace_id": trace_id,
        "user_input": user_input,
        "evidence_policy": to_jsonable(evidence_policy),
        "tool_plan": to_jsonable(tool_plan),
        "collected_evidence_keys": list(to_jsonable(collected_evidence).keys()),
        "deterministic_trace_events": to_jsonable(deterministic_trace_events),
        "final_answer": to_jsonable(final_answer),
    }

    append_jsonl(record, path=path)

