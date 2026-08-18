import { apiFetch } from "./client";
import type {
  CaseDetailResponse,
  CaseFilterContext,
  CaseFilterMetadataResponse,
  CaseListResponse,
} from "../types/api";

export function caseFilterParams(context: CaseFilterContext = {}): URLSearchParams {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(context)) {
    if (value === null || value === undefined || value === "") continue;
    const queryKey = key === "preset" ? "filter_key" : key === "variants" ? "variant" : key;
    if (Array.isArray(value)) {
      value.filter(Boolean).forEach((item) => params.append(queryKey, String(item)));
    } else {
      params.set(queryKey, String(value));
    }
  }
  return params;
}

export function getCases(
  logId: string,
  limit = 50,
  offset = 0,
  filterContext: CaseFilterContext = {},
): Promise<CaseListResponse> {
  const params = caseFilterParams(filterContext);
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  return apiFetch<CaseListResponse>(
    `/api/logs/${logId}/cases?${params.toString()}`,
  );
}

export function getCaseDetail(logId: string, caseId: string): Promise<CaseDetailResponse> {
  return apiFetch<CaseDetailResponse>(`/api/logs/${logId}/cases/${encodeURIComponent(caseId)}`);
}

export function getCaseFilterOptions(
  logId: string,
  attributeColumn?: string,
): Promise<CaseFilterMetadataResponse> {
  const params = new URLSearchParams();
  if (attributeColumn) params.set("attribute_column", attributeColumn);
  return apiFetch<CaseFilterMetadataResponse>(
    `/api/logs/${logId}/filter-options?${params.toString()}`,
  );
}
