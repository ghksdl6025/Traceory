import type { RunResultResponse } from "../types/api";

export function isTerminalRun(run: RunResultResponse | null): boolean {
  return run?.lifecycle_status === "completed" || run?.lifecycle_status === "failed";
}

export function runStatusLabel(run: RunResultResponse | null): string {
  if (!run) return "No analysis yet";
  if (run.lifecycle_status === "failed") return "Analysis failed";
  if (run.lifecycle_status === "completed") return "Analysis complete";
  if (run.lifecycle_status === "running") return "Checking process evidence";
  return "Waiting to start";
}
