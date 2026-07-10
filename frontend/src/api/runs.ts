import { apiFetch } from "./client";
import type { RunArtifactsResponse, RunResultResponse } from "../types/api";

export function getRun(runId: string): Promise<RunResultResponse> {
  return apiFetch<RunResultResponse>(`/api/runs/${runId}`);
}

export function getRunArtifacts(runId: string): Promise<RunArtifactsResponse> {
  return apiFetch<RunArtifactsResponse>(`/api/runs/${runId}/artifacts`);
}
