"""Small file cache for external web evidence."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
from typing import Callable

from web_evidence.provider import WebEvidenceProvider
from web_evidence.schemas import ExternalWebEvidenceResult, ExternalWebSearchRequest


class CachedWebEvidenceProvider:
    def __init__(self, provider: WebEvidenceProvider, cache_dir: Path, ttl_seconds: int) -> None:
        self.provider = provider
        self.provider_name = provider.provider_name
        self.cache_dir = cache_dir
        self.ttl = timedelta(seconds=ttl_seconds)

    def set_cancellation_check(self, callback: Callable[[], bool]) -> None:
        setter = getattr(self.provider, "set_cancellation_check", None)
        if setter is not None:
            setter(callback)

    def search(self, request: ExternalWebSearchRequest) -> ExternalWebEvidenceResult:
        path = self.cache_dir / f"{self._key(request)}.json"
        cached = self._read(path)
        if cached is not None:
            return cached

        result = self.provider.search(request)
        if result.status != "failed":
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            payload = {
                "cached_at": datetime.now(UTC).isoformat(),
                "result": result.model_dump(mode="json"),
            }
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            temporary.replace(path)
        return result.model_copy(
            update={"provider_metadata": {**result.provider_metadata, "cache": "miss"}}
        )

    def _key(self, request: ExternalWebSearchRequest) -> str:
        payload = {
            "provider": self.provider_name,
            "model": getattr(self.provider, "model", None),
            "quality_filter": 1,
            "request": request.model_dump(mode="json"),
        }
        return sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()

    def _read(self, path: Path) -> ExternalWebEvidenceResult | None:
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            cached_at = datetime.fromisoformat(payload["cached_at"])
            if datetime.now(UTC) - cached_at > self.ttl:
                path.unlink(missing_ok=True)
                return None
            result = ExternalWebEvidenceResult.model_validate(payload["result"])
            return result.model_copy(
                update={"provider_metadata": {**result.provider_metadata, "cache": "hit"}}
            )
        except (KeyError, ValueError, json.JSONDecodeError):
            path.unlink(missing_ok=True)
            return None
