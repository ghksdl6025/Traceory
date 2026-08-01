import type { RunResultResponse } from "../types/api";
import { tr } from "../locale";

export function isTerminalRun(run: RunResultResponse | null): boolean {
  return run?.lifecycle_status === "completed" || run?.lifecycle_status === "failed";
}

export function runStatusLabel(run: RunResultResponse | null): string {
  if (!run) return tr("No analysis yet", "Noch keine Analyse");
  if (run.lifecycle_status === "failed") return tr("Analysis failed", "Analyse fehlgeschlagen");
  if (run.lifecycle_status === "completed") return tr("Analysis complete", "Analyse abgeschlossen");
  if (run.lifecycle_status === "running") return tr("Checking process evidence", "Prozessnachweise werden geprüft");
  return tr("Waiting to start", "Wartet auf den Start");
}
