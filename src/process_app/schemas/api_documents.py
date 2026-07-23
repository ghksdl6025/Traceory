from pydantic import BaseModel


class DocumentRecord(BaseModel):
    document_id: str
    log_id: str
    filename: str
    size_bytes: int
    created_at: str
    document_type: str = "text"
    text_char_count: int | None = None


class DocumentListResponse(BaseModel):
    log_id: str
    documents: list[DocumentRecord]
