from datetime import UTC, datetime
from pathlib import Path
import re
from uuid import uuid4

from fastapi import UploadFile

from process_app.config import settings
from process_app.schemas.api_documents import DocumentRecord
from process_app.services.log_service import LogService


class DocumentService:
    allowed_extensions = {".md", ".txt"}

    def save(self, log_id: str, file: UploadFile) -> DocumentRecord:
        if LogService().get_log(log_id) is None:
            raise KeyError(log_id)
        filename = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(file.filename or "document.txt").name)
        if Path(filename).suffix.lower() not in self.allowed_extensions:
            raise ValueError("Only .md and .txt process documents are supported.")
        data = file.file.read(settings.max_upload_size_mb * 1024 * 1024 + 1)
        if len(data) > settings.max_upload_size_mb * 1024 * 1024:
            raise ValueError(f"Document exceeds {settings.max_upload_size_mb} MB.")
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("Document must use UTF-8 encoding.") from exc

        document_id = uuid4().hex
        directory = self._directory(log_id)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{document_id}_{filename}"
        path.write_text(text, encoding="utf-8")
        self._rebuild_corpus(log_id)
        return DocumentRecord(
            document_id=document_id,
            log_id=log_id,
            filename=filename,
            size_bytes=len(data),
            created_at=datetime.now(UTC).isoformat(),
        )

    def list(self, log_id: str) -> list[DocumentRecord] | None:
        if LogService().get_log(log_id) is None:
            return None
        directory = self._directory(log_id)
        if not directory.exists():
            return []
        records = []
        for path in sorted(directory.iterdir()):
            if not path.is_file() or path.name in {"corpus.md", "corpus_index.json"}:
                continue
            document_id, filename = path.name.split("_", 1)
            stat = path.stat()
            records.append(DocumentRecord(
                document_id=document_id,
                log_id=log_id,
                filename=filename,
                size_bytes=stat.st_size,
                created_at=datetime.fromtimestamp(stat.st_ctime, UTC).isoformat(),
            ))
        return records

    def delete(self, log_id: str, document_id: str) -> bool:
        directory = self._directory(log_id)
        matches = list(directory.glob(f"{document_id}_*")) if directory.exists() else []
        if not matches:
            return False
        matches[0].unlink()
        self._rebuild_corpus(log_id)
        return True

    def corpus_path(self, log_id: str) -> Path | None:
        path = self._directory(log_id) / "corpus.md"
        return path if path.exists() and path.stat().st_size else None

    def _directory(self, log_id: str) -> Path:
        return settings.documents_dir / log_id

    def _rebuild_corpus(self, log_id: str) -> None:
        directory = self._directory(log_id)
        sources = [
            path for path in sorted(directory.iterdir())
            if path.is_file() and path.name not in {"corpus.md", "corpus_index.json"}
        ]
        corpus = directory / "corpus.md"
        corpus.write_text(
            "\n\n".join(f"# {path.name.split('_', 1)[1]}\n\n{path.read_text(encoding='utf-8')}" for path in sources),
            encoding="utf-8",
        )
        (directory / "corpus_index.json").unlink(missing_ok=True)
