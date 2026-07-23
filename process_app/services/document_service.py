from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from uuid import uuid4

from fastapi import UploadFile
from pypdf import PdfReader

from process_app.config import settings
from process_app.schemas.api_documents import DocumentRecord
from process_app.services.log_service import LogService


class DocumentService:
    allowed_extensions = {".md", ".txt", ".pdf"}
    generated_filenames = {
        "corpus.md",
        "corpus_index.json",
        "corpus_query_cache.json",
    }
    max_pdf_pages = 500
    max_extracted_chars = 2_000_000

    def save(self, log_id: str, file: UploadFile) -> DocumentRecord:
        if LogService().get_log(log_id) is None:
            raise KeyError(log_id)
        filename = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(file.filename or "document.txt").name)
        suffix = Path(filename).suffix.lower()
        if suffix not in self.allowed_extensions:
            raise ValueError("Only .md, .txt, and text-based .pdf process documents are supported.")
        data = file.file.read(settings.max_upload_size_mb * 1024 * 1024 + 1)
        if len(data) > settings.max_upload_size_mb * 1024 * 1024:
            raise ValueError(f"Document exceeds {settings.max_upload_size_mb} MB.")
        content_hash = sha256(data).hexdigest()
        cache_path = self._cache_path(content_hash)
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        if cache_path.exists():
            text = cache_path.read_text(encoding="utf-8")
        else:
            text = self._extract_text(data, suffix)
            cache_path.write_text(text, encoding="utf-8")

        document_id = uuid4().hex
        directory = self._directory(log_id)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{document_id}_{filename}"
        path.write_bytes(data)
        self._rebuild_corpus(log_id)
        return DocumentRecord(
            document_id=document_id,
            log_id=log_id,
            filename=filename,
            size_bytes=len(data),
            created_at=datetime.now(UTC).isoformat(),
            document_type=suffix.lstrip("."),
            text_char_count=len(text),
        )

    def list(self, log_id: str) -> list[DocumentRecord] | None:
        if LogService().get_log(log_id) is None:
            return None
        directory = self._directory(log_id)
        if not directory.exists():
            return []
        records = []
        for path in sorted(directory.iterdir()):
            if not path.is_file() or path.name in self.generated_filenames:
                continue
            document_id, filename = path.name.split("_", 1)
            stat = path.stat()
            records.append(DocumentRecord(
                document_id=document_id,
                log_id=log_id,
                filename=filename,
                size_bytes=stat.st_size,
                created_at=datetime.fromtimestamp(stat.st_ctime, UTC).isoformat(),
                document_type=path.suffix.lower().lstrip("."),
                text_char_count=len(self._source_text(path)),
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

    def _cache_path(self, content_hash: str) -> Path:
        return settings.document_text_cache_dir / f"{content_hash}.txt"

    def _extract_text(self, data: bytes, suffix: str) -> str:
        if suffix != ".pdf":
            try:
                return data.decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                raise ValueError("Text documents must use UTF-8 encoding.") from exc

        try:
            reader = PdfReader(BytesIO(data))
        except Exception as exc:
            raise ValueError(f"Could not read PDF: {exc}") from exc
        if reader.is_encrypted:
            raise ValueError("Encrypted PDF documents are not supported.")
        if len(reader.pages) > self.max_pdf_pages:
            raise ValueError(f"PDF exceeds the {self.max_pdf_pages}-page limit.")

        parts: list[str] = []
        chars = 0
        try:
            for page_number, page in enumerate(reader.pages, start=1):
                page_text = (page.extract_text() or "").replace("\x00", "").strip()
                if not page_text:
                    continue
                section = f"## Page {page_number}\n\n{page_text}"
                chars += len(section)
                if chars > self.max_extracted_chars:
                    raise ValueError(
                        f"PDF extracted text exceeds {self.max_extracted_chars:,} characters."
                    )
                parts.append(section)
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"Could not extract PDF text: {exc}") from exc

        text = "\n\n".join(parts).strip()
        if not text:
            raise ValueError(
                "No selectable text was found in the PDF. Scanned PDFs require OCR, which is not supported yet."
            )
        return text

    def _source_text(self, path: Path) -> str:
        data = path.read_bytes()
        cache_path = self._cache_path(sha256(data).hexdigest())
        if cache_path.exists():
            return cache_path.read_text(encoding="utf-8")
        text = self._extract_text(data, path.suffix.lower())
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(text, encoding="utf-8")
        return text

    def _rebuild_corpus(self, log_id: str) -> None:
        directory = self._directory(log_id)
        sources = [
            path for path in sorted(directory.iterdir())
            if path.is_file() and path.name not in self.generated_filenames
        ]
        corpus = directory / "corpus.md"
        corpus.write_text(
            "\n\n".join(
                f"# {path.name.split('_', 1)[1]}\n\n{self._source_text(path)}"
                for path in sources
            ),
            encoding="utf-8",
        )
        (directory / "corpus_index.json").unlink(missing_ok=True)
        (directory / "corpus_query_cache.json").unlink(missing_ok=True)
