from fastapi import APIRouter, File, HTTPException, UploadFile

from process_app.api.errors import error_detail
from process_app.schemas.api_documents import DocumentListResponse, DocumentRecord
from process_app.services.document_service import DocumentService

router = APIRouter()


@router.get("/{log_id}/documents", response_model=DocumentListResponse)
def list_documents(log_id: str) -> DocumentListResponse:
    documents = DocumentService().list(log_id)
    if documents is None:
        raise HTTPException(404, detail=error_detail("log_not_found", "Log not found"))
    return DocumentListResponse(log_id=log_id, documents=documents)


@router.post("/{log_id}/documents", response_model=DocumentRecord)
def upload_document(log_id: str, file: UploadFile = File(...)) -> DocumentRecord:
    try:
        return DocumentService().save(log_id, file)
    except KeyError as exc:
        raise HTTPException(404, detail=error_detail("log_not_found", "Log not found")) from exc
    except ValueError as exc:
        raise HTTPException(400, detail=error_detail("invalid_document", str(exc))) from exc


@router.delete("/{log_id}/documents/{document_id}")
def delete_document(log_id: str, document_id: str) -> dict[str, str]:
    if not DocumentService().delete(log_id, document_id):
        raise HTTPException(404, detail=error_detail("document_not_found", "Document not found"))
    return {"status": "deleted", "document_id": document_id}
