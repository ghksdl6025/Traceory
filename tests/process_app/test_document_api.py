from io import BytesIO

from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from process_app.config import settings
from process_app.main import create_app


def text_pdf(text: str) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {NameObject("/F1"): writer._add_object(font)}
            )
        }
    )
    content = DecodedStreamObject()
    content.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(content)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_documents_are_scoped_to_uploaded_log(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "runs_dir", tmp_path / "runs")
    monkeypatch.setattr(settings, "artifacts_dir", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "documents_dir", tmp_path / "documents")

    client = TestClient(create_app())
    log = client.post(
        "/api/logs/upload",
        files={"file": ("sample.csv", b"case_id,activity\n1,A\n", "text/csv")},
    ).json()
    response = client.post(
        f"/api/logs/{log['log_id']}/documents",
        files={"file": ("policy.md", b"# SLA\nComplete within 24 hours.", "text/markdown")},
    )

    assert response.status_code == 200
    documents = client.get(f"/api/logs/{log['log_id']}/documents").json()["documents"]
    assert [item["filename"] for item in documents] == ["policy.md"]
    assert (settings.documents_dir / log["log_id"] / "corpus.md").exists()


def test_document_upload_rejects_unsupported_type(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "documents_dir", tmp_path / "documents")
    client = TestClient(create_app())
    log = client.post(
        "/api/logs/upload",
        files={"file": ("sample.csv", b"case_id,activity\n1,A\n", "text/csv")},
    ).json()

    response = client.post(
        f"/api/logs/{log['log_id']}/documents",
        files={"file": ("policy.exe", b"no", "application/octet-stream")},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["error_code"] == "invalid_document"


def test_pdf_document_is_extracted_and_reuses_text_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "documents_dir", tmp_path / "documents")
    monkeypatch.setattr(settings, "document_text_cache_dir", tmp_path / "document_text_cache")
    client = TestClient(create_app())
    log = client.post(
        "/api/logs/upload",
        files={"file": ("sample.csv", b"case_id,activity\n1,A\n", "text/csv")},
    ).json()
    content = text_pdf("Approval must finish within 24 hours.")

    first = client.post(
        f"/api/logs/{log['log_id']}/documents",
        files={"file": ("policy.pdf", content, "application/pdf")},
    )
    second = client.post(
        f"/api/logs/{log['log_id']}/documents",
        files={"file": ("policy-copy.pdf", content, "application/pdf")},
    )

    assert first.status_code == second.status_code == 200
    assert first.json()["document_type"] == "pdf"
    assert first.json()["text_char_count"] > 0
    corpus = (settings.documents_dir / log["log_id"] / "corpus.md").read_text(
        encoding="utf-8"
    )
    assert "Approval must finish within 24 hours." in corpus
    assert len(list(settings.document_text_cache_dir.glob("*.txt"))) == 1
    (settings.documents_dir / log["log_id"] / "corpus_query_cache.json").write_text(
        "{}",
        encoding="utf-8",
    )
    listed = client.get(f"/api/logs/{log['log_id']}/documents").json()["documents"]
    assert {item["filename"] for item in listed} == {"policy.pdf", "policy-copy.pdf"}


def test_scanned_pdf_without_text_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(settings, "uploads_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "documents_dir", tmp_path / "documents")
    monkeypatch.setattr(settings, "document_text_cache_dir", tmp_path / "document_text_cache")
    client = TestClient(create_app())
    log = client.post(
        "/api/logs/upload",
        files={"file": ("sample.csv", b"case_id,activity\n1,A\n", "text/csv")},
    ).json()
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    buffer = BytesIO()
    writer.write(buffer)

    response = client.post(
        f"/api/logs/{log['log_id']}/documents",
        files={"file": ("scan.pdf", buffer.getvalue(), "application/pdf")},
    )

    assert response.status_code == 400
    assert "OCR" in response.json()["detail"]["message"]
