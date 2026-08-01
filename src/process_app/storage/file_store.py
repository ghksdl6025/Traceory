import json
from pathlib import Path
from threading import Lock
from typing import Any
from uuid import uuid4


_STORE_LOCK = Lock()


def write_json_atomic(path: Path, payload: Any) -> None:
    """Write JSON without leaving a half-written target file."""

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class JsonFileStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def all(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def get(self, key: str) -> dict[str, Any] | None:
        return self.all().get(key)

    def set(self, key: str, value: dict[str, Any]) -> None:
        with _STORE_LOCK:
            data = self.all()
            data[key] = value
            write_json_atomic(self.path, data)

    def delete(self, key: str) -> bool:
        with _STORE_LOCK:
            data = self.all()
            if key not in data:
                return False
            del data[key]
            write_json_atomic(self.path, data)
            return True
