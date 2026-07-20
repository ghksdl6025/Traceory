import { apiFetch } from "./client";
import type { CaseDetailResponse, CaseListResponse } from "../types/api";

export function getCases(logId: string, limit = 50, offset = 0, filterKey = "all"): Promise<CaseListResponse> {
  return apiFetch<CaseListResponse>(
    `/api/logs/${logId}/cases?limit=${limit}&offset=${offset}&filter_key=${encodeURIComponent(filterKey)}`,
  );
}

export function getCaseDetail(logId: string, caseId: string): Promise<CaseDetailResponse> {
  return apiFetch<CaseDetailResponse>(`/api/logs/${logId}/cases/${encodeURIComponent(caseId)}`);
}
