import { apiFetch } from "./client";

export type DocumentRecord = {
  document_id: string;
  log_id: string;
  filename: string;
  size_bytes: number;
  created_at: string;
  document_type: string;
  text_char_count: number | null;
};

export async function listDocuments(logId: string): Promise<DocumentRecord[]> {
  const response = await apiFetch<{ documents: DocumentRecord[] }>(`/api/logs/${logId}/documents`);
  return response.documents;
}

export function uploadDocument(logId: string, file: File): Promise<DocumentRecord> {
  const body = new FormData();
  body.append("file", file);
  return apiFetch(`/api/logs/${logId}/documents`, { method: "POST", body });
}

export function deleteDocument(logId: string, documentId: string): Promise<{ status: string }> {
  return apiFetch(`/api/logs/${logId}/documents/${documentId}`, { method: "DELETE" });
}
