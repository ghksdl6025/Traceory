import { apiFetch } from "./client";
import { getAppLocale } from "../locale";
import type {
  LogColumnMapping,
  CaseFilterContext,
  LogPreviewResponse,
  LogProfileResponse,
  LogUploadResponse,
  MilestonePreviewRequest,
  MilestonePreviewResponse,
  ProcessMapMetric,
  ProcessMapResponse,
  ProcessReplayResponse,
  SourceRowResponse,
} from "../types/api";
import { caseFilterParams } from "./cases";

export function uploadLog(file: File): Promise<LogUploadResponse> {
  const form = new FormData();
  form.append("file", file);
  return apiFetch<LogUploadResponse>("/api/logs/upload", {
    method: "POST",
    body: form,
  });
}

export function getLog(logId: string): Promise<LogUploadResponse> {
  return apiFetch<LogUploadResponse>(`/api/logs/${logId}`);
}

export function confirmLogStructure(
  logId: string,
  request: { header_mode: "first_row_is_names" | "all_rows_are_data"; columns: string[] },
): Promise<LogUploadResponse> {
  return apiFetch<LogUploadResponse>(`/api/logs/${logId}/structure`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });
}

export function listLogs(limit = 20): Promise<LogUploadResponse[]> {
  return apiFetch<LogUploadResponse[]>(`/api/logs?limit=${limit}`);
}

export function deleteLog(logId: string): Promise<{ status: string; log_id: string }> {
  return apiFetch<{ status: string; log_id: string }>(`/api/logs/${logId}`, {
    method: "DELETE",
  });
}

export function saveProcessContext(
  logId: string,
  context: {
    summary: string;
    process_name?: string;
    case_label?: string;
    suggested_kpis: string[];
    suggested_case_filters?: unknown[];
  },
): Promise<LogUploadResponse> {
  return apiFetch<LogUploadResponse>(`/api/logs/${logId}/process-context`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(context),
  });
}

export function inferProcessContext(logId: string, force = false): Promise<LogUploadResponse> {
  const params = new URLSearchParams({
    language: getAppLocale() === "de" ? "German" : "English",
  });
  if (force) params.set("force", "true");
  return apiFetch<LogUploadResponse>(`/api/logs/${logId}/infer-process-context?${params}`, {
    method: "POST",
  });
}

export function getLogProfile(
  logId: string,
  filterContext: CaseFilterContext = {},
): Promise<LogProfileResponse> {
  const params = caseFilterParams(filterContext);
  const query = params.size ? `?${params.toString()}` : "";
  return apiFetch<LogProfileResponse>(`/api/logs/${logId}/profile${query}`);
}

export function getLogPreview(logId: string): Promise<LogPreviewResponse> {
  return apiFetch<LogPreviewResponse>(`/api/logs/${logId}/preview?limit=20`);
}

export function getSourceRow(
  logId: string,
  sourceRowNumber: number,
): Promise<SourceRowResponse> {
  return apiFetch<SourceRowResponse>(`/api/logs/${logId}/source-rows/${sourceRowNumber}`);
}

export function getMilestonePreview(
  logId: string,
  request: MilestonePreviewRequest = {},
): Promise<MilestonePreviewResponse> {
  return apiFetch<MilestonePreviewResponse>(`/api/logs/${logId}/milestone-preview`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });
}

export function convertMilestones(
  logId: string,
  request: MilestonePreviewRequest,
): Promise<LogUploadResponse> {
  return apiFetch<LogUploadResponse>(`/api/logs/${logId}/milestone-conversion`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });
}

export function saveColumnMapping(
  logId: string,
  mapping: LogColumnMapping,
): Promise<LogUploadResponse> {
  return apiFetch<LogUploadResponse>(`/api/logs/${logId}/column-mapping`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(mapping),
  });
}

export function getProcessMap(
  logId: string,
  metric: ProcessMapMetric = "frequency",
  filterContext: CaseFilterContext = {},
): Promise<ProcessMapResponse> {
  const params = caseFilterParams(filterContext);
  params.set("metric", metric);
  params.set("max_nodes", "500");
  params.set("max_edges", "1000");
  return apiFetch<ProcessMapResponse>(`/api/logs/${logId}/process-map?${params.toString()}`);
}

export function getProcessReplay(
  logId: string,
  filterContext: CaseFilterContext = {},
  frameLimit = 180,
): Promise<ProcessReplayResponse> {
  const params = caseFilterParams(filterContext);
  params.set("frame_limit", String(frameLimit));
  return apiFetch<ProcessReplayResponse>(`/api/logs/${logId}/process-replay?${params.toString()}`);
}
