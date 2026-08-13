import { presentRunOutcome, type RunOutcomeSnapshot } from "../../adapters/runAdapter";
import type { RunEvent } from "../../types/api";

export type AskPhase = "Plan" | "Evidence" | "Answer";
export type AskPhaseStatus = "waiting" | "active" | "complete" | "degraded" | "failed";

function hasCompletedActivity(events: RunEvent[], activities: string[]): boolean {
  return events.some((event) => event.status === "completed" && activities.includes(event.activity));
}

export function phaseStatus(
  phase: AskPhase,
  events: RunEvent[],
  run: RunOutcomeSnapshot | null,
): AskPhaseStatus {
  const outcome = presentRunOutcome(run);
  const planComplete = hasCompletedActivity(events, ["Planning completed", "Full MCP-backed flow started"]);
  const evidenceComplete = hasCompletedActivity(events, ["Evidence collection completed", "MCP evidence collection completed"]);
  if (phase === "Answer") {
    if (outcome.kind === "generated") return "complete";
    if (["deterministic_fallback", "insufficient_evidence", "needs_clarification", "partial", "blocked", "cancelled"].includes(outcome.kind)) return "degraded";
    if (outcome.kind === "failed") return "failed";
    if (outcome.kind === "running" && evidenceComplete) return "active";
    return "waiting";
  }
  if (phase === "Plan") {
    if (planComplete) return "complete";
    if (outcome.kind === "running") return "active";
    return "waiting";
  }
  if (evidenceComplete) return "complete";
  if (outcome.kind === "running" && planComplete) return "active";
  return "waiting";
}
