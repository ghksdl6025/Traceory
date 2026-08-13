import { apiFetch } from "./client";
import type { RunArtifactsResponse, RunEventsResponse, RunResultResponse } from "../types/api";

export function getRun(runId: string): Promise<RunResultResponse> {
  return apiFetch<RunResultResponse>(`/api/runs/${runId}`);
}

export function cancelRun(runId: string): Promise<RunResultResponse> {
  return apiFetch<RunResultResponse>(`/api/runs/${runId}/cancel`, { method: "POST" });
}

export function getRunArtifacts(runId: string): Promise<RunArtifactsResponse> {
  return apiFetch<RunArtifactsResponse>(`/api/runs/${runId}/artifacts`);
}

export function getRunEvents(runId: string): Promise<RunEventsResponse> {
  return apiFetch<RunEventsResponse>(`/api/runs/${runId}/events`);
}
