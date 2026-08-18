"""Disk cache for deterministic log analysis results."""

from hashlib import sha256
import json
from pathlib import Path
from threading import Lock
from typing import Any, Callable, TypeVar
from uuid import uuid4

from pydantic import BaseModel

from process_app.config import settings

T = TypeVar("T", bound=BaseModel)
CACHE_VERSION = 2
_CACHE_LOCKS: dict[str, Lock] = {}
_CACHE_LOCKS_GUARD = Lock()


class AnalysisCache:
    def get(self, log: Any, operation: str, parameters: dict[str, Any], model: type[T]) -> T | None:
        path = self._path(log, operation, parameters)
        if not path.exists():
            return None
        try:
            return model.model_validate_json(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            path.unlink(missing_ok=True)
            return None

    def set(self, log: Any, operation: str, parameters: dict[str, Any], value: T) -> T:
        path = self._path(log, operation, parameters)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
        try:
            temporary.write_text(value.model_dump_json(indent=2), encoding="utf-8")
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
        return value

    def lock(self, log: Any, operation: str, parameters: dict[str, Any]) -> Lock:
        """Serialize cache-miss computation for one exact analysis key."""
        key = str(self._path(log, operation, parameters))
        with _CACHE_LOCKS_GUARD:
            return _CACHE_LOCKS.setdefault(key, Lock())

    def get_or_compute(
        self,
        log: Any,
        operation: str,
        parameters: dict[str, Any],
        model: type[T],
        compute: Callable[[], T],
    ) -> T:
        cached = self.get(log, operation, parameters, model)
        if cached is not None:
            return cached
        with self.lock(log, operation, parameters):
            cached = self.get(log, operation, parameters, model)
            return cached if cached is not None else self.set(
                log, operation, parameters, compute()
            )

    def _path(self, log: Any, operation: str, parameters: dict[str, Any]) -> Path:
        identity = log.content_hash or log.log_id
        payload = {
            "version": CACHE_VERSION,
            "operation": operation,
            "mapping": log.column_mapping.model_dump(mode="json") if log.column_mapping else None,
            "structure_fingerprint": getattr(log, "structure_fingerprint", None),
            "process_context": log.process_context.model_dump(mode="json") if log.process_context else None,
            "parameters": parameters,
        }
        key = sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()
        # Derive the root from data_dir so isolated test/app instances do not share cache files.
        return settings.data_dir / "analysis_cache" / identity / f"{key}.json"
