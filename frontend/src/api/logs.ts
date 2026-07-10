import { apiFetch } from "./client";
import type {
  LogPreviewResponse,
  LogProfileResponse,
  LogUploadResponse,
  ProcessMapResponse,
} from "../types/api";

export function uploadLog(file: File): Promise<LogUploadResponse> {
  const form = new FormData();
  form.append("file", file);
  return apiFetch<LogUploadResponse>("/api/logs/upload", {
    method: "POST",
    body: form,
  });
}

export function getLogProfile(logId: string): Promise<LogProfileResponse> {
  return apiFetch<LogProfileResponse>(`/api/logs/${logId}/profile`);
}

export function getLogPreview(logId: string): Promise<LogPreviewResponse> {
  return apiFetch<LogPreviewResponse>(`/api/logs/${logId}/preview?limit=20`);
}

export function getProcessMap(logId: string): Promise<ProcessMapResponse> {
  return apiFetch<ProcessMapResponse>(`/api/logs/${logId}/process-map?metric=performance`);
}
