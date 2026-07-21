from process_app.config import settings


def ensure_app_dirs() -> None:
    for path in [
        settings.data_dir,
        settings.uploads_dir,
        settings.runs_dir,
        settings.artifacts_dir,
        settings.conversations_dir,
        settings.documents_dir,
        settings.web_evidence_cache_dir,
    ]:
        path.mkdir(parents=True, exist_ok=True)
