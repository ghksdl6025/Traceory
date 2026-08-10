import type { RunResultResponse } from "../types/api";
import { tr } from "../locale";

export type RunOutcomeTone = "neutral" | "progress" | "success" | "warning" | "danger";
export type RunOutcomeKind =
  | "idle"
  | "queued"
  | "running"
  | "generated"
  | "deterministic_fallback"
  | "insufficient_evidence"
  | "blocked"
  | "failed";
export type RunOutcomeSnapshot = Pick<
  RunResultResponse,
  "lifecycle_status" | "runtime_status" | "inference_status" | "failure_code" | "answer"
>;
export type RunOutcomePresentation = {
  kind: RunOutcomeKind;
  tone: RunOutcomeTone;
  label: string;
  description: string;
  answerAvailable: boolean;
};

export function isTerminalRun(run: RunResultResponse | null): boolean {
  return run?.lifecycle_status === "completed" || run?.lifecycle_status === "failed";
}

export function runStatusLabel(run: RunResultResponse | null): string {
  return presentRunOutcome(run).label;
}

export function snapshotRunOutcome(run: RunResultResponse): RunOutcomeSnapshot {
  return {
    lifecycle_status: run.lifecycle_status,
    runtime_status: run.runtime_status,
    inference_status: run.inference_status,
    failure_code: run.failure_code,
    answer: run.answer,
  };
}

export function runAssistantText(run: RunResultResponse, fallback: string): string {
  return run.user_message?.trim() || run.answer?.trim() || fallback;
}

export function presentRunOutcome(run: RunOutcomeSnapshot | null): RunOutcomePresentation {
  const answerAvailable = Boolean(run?.answer?.trim());
  if (!run) return outcome("idle", "neutral", tr("No analysis yet", "Noch keine Analyse"), "", false);
  if (run.lifecycle_status === "queued") {
    return outcome("queued", "progress", tr("Waiting to start", "Wartet auf den Start"), "", answerAvailable);
  }
  if (run.lifecycle_status === "running") {
    return outcome("running", "progress", tr("Checking process evidence", "Prozessnachweise werden geprüft"), "", answerAvailable);
  }
  if (run.runtime_status === "blocked") {
    return outcome(
      "blocked",
      "warning",
      tr("Action blocked safely", "Aktion sicher blockiert"),
      tr(
        "The analysis was preserved, but the proposed action did not pass the safety contract.",
        "Die Analyse bleibt verfügbar, aber die vorgeschlagene Aktion erfüllte die Sicherheitsanforderungen nicht.",
      ),
      answerAvailable,
    );
  }
  if (run.inference_status === "deterministic_fallback") {
    return outcome(
      "deterministic_fallback",
      "warning",
      run.lifecycle_status === "failed"
        ? tr("Analysis interrupted · verified result shown", "Analyse unterbrochen · überprüftes Ergebnis angezeigt")
        : tr("Verified fallback result", "Überprüftes Ersatzergebnis"),
      tr(
        "The AI interpretation did not complete. Traceory is showing a matching verified Story fact.",
        "Die KI-Interpretation wurde nicht abgeschlossen. Traceory zeigt einen passenden überprüften Story-Fakt.",
      ),
      answerAvailable,
    );
  }
  if (run.inference_status === "insufficient_evidence") {
    return outcome(
      "insufficient_evidence",
      "warning",
      run.lifecycle_status === "failed"
        ? tr("Analysis stopped without enough evidence", "Analyse ohne ausreichende Nachweise beendet")
        : tr("Not enough verified evidence", "Nicht genügend überprüfte Nachweise"),
      tr(
        "Traceory could not answer this question from the available verified evidence.",
        "Traceory konnte diese Frage mit den verfügbaren überprüften Nachweisen nicht beantworten.",
      ),
      answerAvailable,
    );
  }
  if (run.failure_code === "agent_output_validation_failed") {
    return outcome(
      "failed",
      "danger",
      tr("AI response could not be processed", "KI-Antwort konnte nicht verarbeitet werden"),
      tr(
        "Traceory found process evidence, but the AI response did not match the required format.",
        "Traceory hat Prozessnachweise gefunden, aber die KI-Antwort entsprach nicht dem erforderlichen Format.",
      ),
      answerAvailable,
    );
  }
  if (run.failure_code === "provider_failed") {
    return outcome(
      "failed",
      "danger",
      tr("AI service unavailable", "KI-Dienst nicht verfügbar"),
      tr(
        "The verified Process Story remains available.",
        "Die überprüfte Process Story bleibt verfügbar.",
      ),
      answerAvailable,
    );
  }
  if (run.lifecycle_status === "failed" || run.runtime_status === "failed") {
    return outcome("failed", "danger", tr("Analysis failed", "Analyse fehlgeschlagen"), "", answerAvailable);
  }
  if (run.lifecycle_status === "completed" && run.inference_status === "generated") {
    return outcome("generated", "success", tr("Analysis complete", "Analyse abgeschlossen"), "", answerAvailable);
  }
  return outcome(
    "idle",
    "neutral",
    tr("Analysis result available", "Analyseergebnis verfügbar"),
    "",
    answerAvailable,
  );
}

function outcome(
  kind: RunOutcomeKind,
  tone: RunOutcomeTone,
  label: string,
  description: string,
  answerAvailable: boolean,
): RunOutcomePresentation {
  return { kind, tone, label, description, answerAvailable };
}
