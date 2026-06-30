import json
from dataclasses import asdict, is_dataclass
from enum import Enum
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LOG_DIR = Path("logs")
LOG_FILE = LOG_DIR/ "executions.jsonl"

def _to_jsonable(value: Any) -> Any:
    """
    Convert Pydantic models and other objects into JSON-serializable values.
    """
    if value is None:
        return None
    
    if hasattr(value, "model_dump"):
        return value.model_dump()
    
    if hasattr(value, "dict"):
        try:
            return _to_jsonable(value.dict())
        except TypeError:
            pass
    
    if is_dataclass(value):
        return _to_jsonable(asdict(value))

    if isinstance(value, Enum):
        return value.value
    
    if isinstance(value, dict):
        return {k: _to_jsonable(v) for k, v in value.items()}
    
    if isinstance(value, (list, tuple, set)):
        return [_to_jsonable(v) for v in value]
    
    if isinstance(value, Path):
        return str(value)
    
    return value

def append_execution_log(state: dict[str, Any]) -> None:
    """
    Append one full process-agent execution to a JSONL file.
    """
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "user_input": _to_jsonable(state.get("user_input")),
        "policy": _to_jsonable(state.get("policy")),
        "tool_plan": _to_jsonable(state.get("tool_plan")),
        "collected_evidence": _to_jsonable(state.get("collected_evidence")),
        "agent_input": _to_jsonable(state.get("agent_input")),
        "answer": _to_jsonable(state.get("answer"))
    }

    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
