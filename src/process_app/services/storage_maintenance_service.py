from pathlib import Path
import shutil

from process_app.config import settings
from process_app.schemas.api_settings import StorageAreaStatus, StorageCleanupResponse, StorageStatusResponse


class StorageMaintenanceService:
    def status(self) -> StorageStatusResponse:
        return StorageStatusResponse(
            areas=[
                _area("Imported and analysis logs", settings.uploads_dir, "user_data"),
                _area("Process documents", settings.documents_dir, "user_data"),
                _area("Runs", settings.runs_dir, "runtime_artifacts"),
                _area("Artifacts", settings.artifacts_dir, "runtime_artifacts"),
                _area("Conversations", settings.conversations_dir, "runtime_artifacts"),
                _area("Analysis cache", settings.data_dir / "analysis_cache", "cache"),
                _area("Document text cache", settings.document_text_cache_dir, "cache"),
                _area("Web evidence cache", settings.web_evidence_cache_dir, "cache"),
            ]
        )

    def clear_caches(self) -> StorageCleanupResponse:
        return StorageCleanupResponse(
            cleared=[
                _clear(settings.data_dir / "analysis_cache"),
                _clear(settings.document_text_cache_dir),
                _clear(settings.web_evidence_cache_dir),
            ]
        )

    def clear_runtime_artifacts(self) -> StorageCleanupResponse:
        return StorageCleanupResponse(
            cleared=[
                _clear(settings.runs_dir),
                _clear(settings.artifacts_dir),
                _clear(settings.conversations_dir),
            ]
        )


def _area(name: str, path: Path, kind: str) -> StorageAreaStatus:
    return StorageAreaStatus(
        name=name,
        path=str(path),
        kind=kind,
        size_bytes=_size(path),
    )


def _size(path: Path) -> int:
    if not path.exists():
        return 0
    if path.is_file():
        return path.stat().st_size
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def _clear(path: Path) -> str:
    if path.exists():
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
    path.mkdir(parents=True, exist_ok=True)
    return str(path)
