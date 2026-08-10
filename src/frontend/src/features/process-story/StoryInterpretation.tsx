import { CircleHelp } from "lucide-react";
import "./StoryInterpretation.css";
import { localeTag, tr } from "../../locale";
import type { FindingReviewRecord, FindingReviewRequest } from "../../types/api";
import type { ProcessStoryViewModel } from "./adapter";

type Finding = ProcessStoryViewModel["findings"][number];
type FeedbackState = "idle" | "saving" | "saved" | "error";

type StoryInterpretationProps = {
  story: ProcessStoryViewModel;
  priorityFinding?: Finding;
  inferenceReview?: FindingReviewRecord;
  reusedInferenceFeedback?: FindingReviewRecord;
  inferenceCorrection: string;
  inferenceFeedbackState: FeedbackState;
  inferenceFeedbackError: string;
  evidenceLabel: (evidenceId: string) => string;
  onCorrectionChange: (value: string) => void;
  onSaveFeedback: (verdict: NonNullable<FindingReviewRequest["verdict"]>, correction?: string) => Promise<void>;
  onSelectFinding: (findingId: string) => void;
};

function formatShare(value: number): string {
  return `${(value * 100).toLocaleString(localeTag(), { maximumFractionDigits: 1 })}%`;
}

export function StoryInterpretation({
  story,
  priorityFinding,
  inferenceReview,
  reusedInferenceFeedback,
  inferenceCorrection,
  inferenceFeedbackState,
  inferenceFeedbackError,
  evidenceLabel,
  onCorrectionChange,
  onSaveFeedback,
  onSelectFinding,
}: StoryInterpretationProps) {
  const outcomeItem = story.perspective.caseLabel.trim().toLocaleLowerCase() || "item";
  const outcomeItems = outcomeItem.endsWith("s") ? outcomeItem : `${outcomeItem}s`;
  const inferenceConfidence = story.inference ? {
    low: tr("Low confidence", "Niedrige Sicherheit"),
    medium: tr("Medium confidence", "Mittlere Sicherheit"),
    high: tr("High confidence", "Hohe Sicherheit"),
  }[story.inference.confidence] : "";
  const solutionLevel = {
    low: tr("Low", "Niedrig"),
    medium: tr("Medium", "Mittel"),
    high: tr("High", "Hoch"),
  };
  const inferenceVerdictLabel = inferenceReview?.verdict ? {
    plausible: tr("Marked likely right", "Als wahrscheinlich richtig markiert"),
    confirmed: tr("Confirmed", "Bestätigt"),
    rejected: tr("Marked not relevant", "Als nicht relevant markiert"),
    corrected: tr("Correction saved", "Korrektur gespeichert"),
  }[inferenceReview.verdict] : "";

  return (
    <>
      {story.terminalOutcomeSummary && story.terminalOutcomeSummary.values.length > 0 && (
        <section className="process-story-terminal-outcomes" aria-labelledby="process-story-terminal-outcomes-title">
          <p className="eyebrow">{tr("Observed", "Beobachtet")}</p>
          <h2 id="process-story-terminal-outcomes-title">{tr("What happened", "Was passiert ist")}</h2>
          <ul>
            {story.terminalOutcomeSummary.values.map((outcome) => (
              <li key={outcome.value}>
                <strong>{outcome.count.toLocaleString(localeTag())} {tr(outcome.count === 1 ? outcomeItem : outcomeItems, outcome.count === 1 ? "Vorgang" : "Vorgänge")}</strong>
                {" — "}
                <strong>{outcome.value}</strong>
                <span>{formatShare(outcome.rate)}</span>
              </li>
            ))}
          </ul>
          {story.terminalOutcomeSummary.assumptionRequiresConfirmation && story.terminalOutcomeSummary.inferredCompletionValues.length > 0 && (
            <div className="process-story-terminal-assumption">
              <strong>{tr("Treated as finished", "Als erledigt gewertet")}:</strong>{" "}
              {story.terminalOutcomeSummary.inferredCompletionValues.join(", ")}.{" "}
              {tr("The counts stay the same.", "Die Zahlen bleiben gleich.")}
              {story.terminalOutcomeSummary.completionAssumption && (
                <details>
                  <summary className="process-story-help" title={tr("Why this guess?", "Warum diese Einschätzung?")}>
                    <CircleHelp aria-hidden="true" />
                    <span className="sr-only">{tr("Why this guess?", "Warum diese Einschätzung?")}</span>
                  </summary>
                  <p>{story.terminalOutcomeSummary.completionAssumption}</p>
                </details>
              )}
            </div>
          )}
        </section>
      )}
      {story.inference && (
        <section className="process-story-inference" aria-labelledby="process-story-inference-title">
          <header className="process-story-inference-header">
            <div>
              <p className="eyebrow">{tr("Main issue", "Hauptproblem")}</p>
              <h2 id="process-story-inference-title">{story.inference.hypothesis}</h2>
            </div>
            <span>{tr("Traceory's guess", "Traceorys Vermutung")} · {inferenceConfidence}</span>
          </header>
          {story.inference.solutionOptions.length > 0 ? (
            <section className="process-story-solutions" aria-labelledby="process-story-solutions-title">
              <h3 id="process-story-solutions-title">{tr("Ideas to try", "Ideen zum Ausprobieren")}</h3>
              <p className="muted">{tr("Nothing changes automatically.", "Es wird nichts automatisch geändert.")}</p>
              <div className="process-story-solution-grid">
                {story.inference.solutionOptions.map((solution) => (
                  <article key={solution.title}>
                    <h4>{solution.title}</h4>
                    <p>{solution.mechanism}</p>
                    <p className="process-story-solution-levels">
                      <span>{tr("Effort", "Aufwand")}: {solutionLevel[solution.effort]}</span>
                      <span>{tr("Risk", "Risiko")}: {solutionLevel[solution.risk]}</span>
                    </p>
                    <p><strong>{tr("First step", "Erster Schritt")}:</strong> {solution.reversibleFirstStep}</p>
                    <details className="process-story-solution-details">
                      <summary>{tr("More", "Mehr")}</summary>
                      <div>
                        <p><strong>{tr("Downside", "Nachteil")}:</strong> {solution.tradeoff}</p>
                        <p><strong>{tr("A good sign", "Woran Sie Erfolg erkennen")}:</strong> {solution.successMeasure}</p>
                        {solution.assumptions.length > 0 && <p><strong>{tr("Needed for this idea", "Dafür müsste gelten")}:</strong> {solution.assumptions.join("; ")}</p>}
                        <p><strong>{tr("Why this idea", "Grundlage der Idee")}:</strong></p>
                        <ul>{solution.supportingEvidenceRefs.map((evidenceId) => <li key={evidenceId}>{evidenceLabel(evidenceId)}</li>)}</ul>
                      </div>
                    </details>
                  </article>
                ))}
              </div>
            </section>
          ) : (
            <p className="muted">{tr("More evidence needed. Check the affected work first.", "Es fehlen noch Belege. Prüfen Sie zuerst die betroffenen Vorgänge.")}</p>
          )}
          {priorityFinding && (
            <div className="process-story-inference-feedback">
              {reusedInferenceFeedback && (
                <p className="muted">
                  {tr("Saved feedback applied.", "Gespeichertes Feedback berücksichtigt.")}
                  {reusedInferenceFeedback.correction && <> {tr("Your correction", "Ihre Korrektur")}: {reusedInferenceFeedback.correction}</>}
                </p>
              )}
              <strong>{tr("Is this right?", "Stimmt das?")}</strong>
              <button aria-pressed={inferenceReview?.verdict === "plausible"} className="ghost" disabled={inferenceFeedbackState === "saving"} onClick={() => void onSaveFeedback("plausible")} type="button">{tr("Looks right", "Passt")}</button>
              <button aria-pressed={inferenceReview?.verdict === "rejected"} className="ghost" disabled={inferenceFeedbackState === "saving"} onClick={() => void onSaveFeedback("rejected")} type="button">{tr("Not right", "Passt nicht")}</button>
              <details>
                <summary>{tr("Correct it", "Korrigieren")}</summary>
                <form onSubmit={(event) => { event.preventDefault(); void onSaveFeedback("corrected", inferenceCorrection); }}>
                  <input aria-label={tr("Correction", "Korrektur")} maxLength={1000} onChange={(event) => onCorrectionChange(event.target.value)} placeholder={tr("What is wrong?", "Was stimmt nicht?")} value={inferenceCorrection} />
                  <button disabled={!inferenceCorrection.trim() || inferenceFeedbackState === "saving"} type="submit">{tr("Save", "Speichern")}</button>
                </form>
              </details>
              <button className="ghost" onClick={() => onSelectFinding(priorityFinding.findingId)} type="button">
                {tr(
                  `Open ${priorityFinding.affectedCaseCount.toLocaleString(localeTag())} ${priorityFinding.affectedCaseCount === 1 ? outcomeItem : outcomeItems}`,
                  `${priorityFinding.affectedCaseCount.toLocaleString(localeTag())} ${priorityFinding.affectedCaseCount === 1 ? "Vorgang" : "Vorgänge"} öffnen`,
                )}
              </button>
              {inferenceReview?.verdict && <small>{inferenceVerdictLabel}</small>}
              {inferenceFeedbackError && <small role="alert">{inferenceFeedbackError}</small>}
            </div>
          )}
          <div className="process-story-inference-grid">
            <article>
              <h3>{tr("Why Traceory thinks this", "Warum Traceory das vermutet")}</h3>
              <ul>{story.inference.supportingEvidenceRefs.map((evidenceId) => <li key={evidenceId}>{evidenceLabel(evidenceId)}</li>)}</ul>
            </article>
            <article>
              <h3>{tr("Check next", "Als Nächstes prüfen")}</h3>
              <p>{story.inference.solutionOptions.length > 0 ? story.inference.nextCheck : tr("Check the affected work and source rows first.", "Prüfen Sie zuerst die betroffenen Vorgänge und Quelldaten.")}</p>
            </article>
          </div>
          {(story.inference.counterevidenceRefs.length > 0 || story.inference.alternatives.length > 0 || story.inference.limitations.length > 0) && (
            <details className="process-story-calculation">
              <summary>{tr("Other possibilities", "Weitere Möglichkeiten")}</summary>
              {story.inference.counterevidenceRefs.length > 0 && <><h3>{tr("What does not fit", "Was nicht dazu passt")}</h3><ul>{story.inference.counterevidenceRefs.map((evidenceId) => <li key={evidenceId}>{evidenceLabel(evidenceId)}</li>)}</ul></>}
              {story.inference.alternatives.length > 0 && <><h3>{tr("Other explanations", "Andere Erklärungen")}</h3><ul>{story.inference.alternatives.map((alternative) => <li key={alternative.hypothesis}>{alternative.hypothesis}</li>)}</ul></>}
              {story.inference.limitations.length > 0 && <><h3>{tr("Missing information", "Fehlende Informationen")}</h3><ul>{story.inference.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}</ul></>}
            </details>
          )}
        </section>
      )}
    </>
  );
}
