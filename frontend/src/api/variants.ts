import { apiFetch } from "./client";
import { caseFilterParams } from "./cases";
import type {
  CaseFilterContext,
  VariantComparisonResponse,
  VariantListResponse,
} from "../types/api";

export function getVariants(
  logId: string,
  limit = 20,
  offset = 0,
  filterContext: CaseFilterContext = {},
): Promise<VariantListResponse> {
  const params = caseFilterParams(filterContext);
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  return apiFetch<VariantListResponse>(`/api/logs/${logId}/variants?${params.toString()}`);
}

export function compareVariants(
  logId: string,
  leftVariant: string,
  rightVariant: string,
): Promise<VariantComparisonResponse> {
  const params = new URLSearchParams({
    left_variant: leftVariant,
    right_variant: rightVariant,
  });
  return apiFetch<VariantComparisonResponse>(
    `/api/logs/${logId}/variant-comparison?${params.toString()}`,
  );
}
