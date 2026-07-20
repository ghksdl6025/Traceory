import { apiFetch } from "./client";
import type { VariantListResponse } from "../types/api";

export function getVariants(logId: string, limit = 20, offset = 0): Promise<VariantListResponse> {
  return apiFetch<VariantListResponse>(`/api/logs/${logId}/variants?limit=${limit}&offset=${offset}`);
}
