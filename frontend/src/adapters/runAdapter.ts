import type { RunResultResponse } from "../types/api";

export function isTerminalRun(run: RunResultResponse | null): boolean {
  return run?.lifecycle_status === "completed" || run?.lifecycle_status === "failed";
}

export function runStatusLabel(run: RunResultResponse | null): string {
  if (!run) return "No run";
  return `${run.lifecycle_status}${run.runtime_status ? ` / ${run.runtime_status}` : ""}`;
}
