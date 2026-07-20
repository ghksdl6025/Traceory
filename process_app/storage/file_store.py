import json
from pathlib import Path
from typing import Any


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
        data = self.all()
        data[key] = value
        self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def delete(self, key: str) -> bool:
        data = self.all()
        if key not in data:
            return False
        del data[key]
        self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return True
