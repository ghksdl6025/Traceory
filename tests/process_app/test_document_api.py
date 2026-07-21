from fastapi.testclient import TestClient

from process_app.config import settings
from process_app.main import create_app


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
