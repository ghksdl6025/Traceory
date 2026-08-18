import { Background, Controls, ReactFlow } from "@xyflow/react";
import { useMemo, useState } from "react";
import { CircleHelp, ListChecks, RotateCcw, Route, TriangleAlert } from "lucide-react";
import { adaptProcessMap } from "../../adapters/processMapAdapter";
import { formatSeconds } from "../../adapters/profileAdapter";
import { edgeTypes, nodeTypes, ProcessMapViewportBridge } from "../process-map/ProcessMapGraph";
import { replaceCurrentRunUrl } from "../../navigation/runUrl";
import { localeTag, tr } from "../../locale";
import type { FindingReviewRequest } from "../../types/api";
import type { ProcessStoryViewModel } from "./adapter";
import { StoryError, StoryMessage } from "./StoryStates";
import { StoryInterpretation } from "./StoryInterpretation";
import { sourceReferenceKey, useProcessStorySelection } from "./useProcessStorySelection";
import { useProcessStoryMap } from "./useProcessStoryMap";
import { useFindingReviews } from "./useFindingReviews";
import { ProcessStoryAsk } from "./ProcessStoryAsk";
import { findingDestinationHref as buildFindingDestinationHref } from "./processStoryNavigation";

export type ProcessStoryDisplayState = "ready" | "loading" | "empty" | "degraded" | "failed";

type ProcessStoryViewProps = {
  story?: ProcessStoryViewModel;
  state?: ProcessStoryDisplayState;
  errorMessage?: string;
  onRetry?: () => void;
  loadingMessage?: string;
  priorityLoading?: boolean;
};

type FindingType = ProcessStoryViewModel["findings"][number]["findingType"];

const findingReviewNotes: Record<FindingType, [string, string]> = {
  long_wait: ["This does not prove that a target was missed.", "Das beweist noch keine Zielverfehlung."],
  rework: ["The repeat may be normal. Check the affected work before changing anything.", "Die Wiederholung kann normal sein. Prüfen Sie die betroffenen Vorgänge, bevor Sie etwas ändern."],
  negative_outcome: ["Traceory guessed the meaning from the step name. Check the affected work first.", "Traceory hat die Bedeutung aus dem Schrittnamen abgeleitet. Prüfen Sie zuerst die betroffenen Vorgänge."],
  unresolved: ["The work may still have been in progress when the data ended.", "Die Vorgänge waren am Ende der Daten möglicherweise noch in Bearbeitung."],
};


function formatStoryDate(value: string | null): string {
  if (!value) return tr("Unavailable", "Nicht verfügbar");
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString(localeTag(), { dateStyle: "medium" });
}

function plainSegmentAttribute(value: string): string {
  return value.trim().toLocaleLowerCase() === "outcome"
    ? tr("Result", "Ergebnis")
    : value.replaceAll("_", " ");
}

function plainSegmentValue(value: string): string {
  if (value.trim().toLocaleLowerCase() === "true") return tr("Yes", "Ja");
  if (value.trim().toLocaleLowerCase() === "false") return tr("No", "Nein");
  return value;
}

export function ProcessStoryView({ story, state = "ready", errorMessage, onRetry, loadingMessage, priorityLoading = false }: ProcessStoryViewProps) {
  const storySelection = useProcessStorySelection(story);
  const {
    selectedStageId,
    selectedFindingId,
    selectedCaseId,
    caseDetail,
    caseError,
    sourceReference,
    invalidSelection,
    sourceRow,
    sourceError,
  } = storySelection;
  const storyMap = useProcessStoryMap(
    story?.generatedLogId ?? null,
    story?.findings.find((finding) => finding.findingId === selectedFindingId)?.findingType,
  );
  const {
    processMap,
    variants,
    metric: processMapMetric,
    setMetric: setProcessMapMetric,
    visible: showProcessMap,
    setVisible: setShowProcessMap,
    error: mapError,
  } = storyMap;
  const findingReview = useFindingReviews(story, selectedFindingId, onRetry);
  const {
    reviews: findingReviews,
    draft: reviewDraft,
    setDraft: setReviewDraft,
    state: reviewState,
    error: reviewError,
    inferenceCorrection,
    setInferenceCorrection,
    inferenceFeedbackState,
    inferenceFeedbackError,
    followupLogs,
    followupLogId,
    setFollowupLogId,
    remeasurement,
    remeasureState,
    remeasureError,
  } = findingReview;
  const [askResetKey, setAskResetKey] = useState(0);
  const [affectedCaseLimit, setAffectedCaseLimit] = useState(5);

  const visibleEvidence = useMemo(() => {
    const activeFinding = story?.findings.find((finding) => finding.findingId === selectedFindingId);
    if (!activeFinding) return [];
    const matchingCaseReferences = selectedCaseId
      ? activeFinding.evidenceRefs.filter((reference) => reference.case_id === selectedCaseId)
      : [];
    return matchingCaseReferences.length > 0 ? matchingCaseReferences : activeFinding.evidenceRefs;
  }, [selectedCaseId, selectedFindingId, story]);

  const activeFindingForMap = story?.findings.find((finding) => finding.findingId === selectedFindingId) ?? null;
  const focusedStageLabels = activeFindingForMap?.stageIds
    .map((stageId) => story?.stages.find((stage) => stage.stageId === stageId)?.label)
    .filter((label): label is string => Boolean(label)) ?? [];
  const mapView = useMemo(
    () => adaptProcessMap(processMap, processMapMetric, 5, variants, focusedStageLabels, "horizontal", "complete"),
    [focusedStageLabels.join("|"), processMap, processMapMetric, variants, localeTag()],
  );
  const storyMapNodes = useMemo(() => {
    const stages = [...(story?.stages ?? [])].sort((left, right) => left.position - right.position);
    return mapView.nodes.map((node) => {
      const stage = stages.find((item) => item.label === node.data.label);
      if (!stage) return node;
      return {
        ...node,
        data: {
          ...node.data,
          onSelect: () => storySelection.selectStage(stage.stageId),
        },
      };
    });
  }, [mapView.nodes, story?.stages]);
  const focusedMapNodes = mapView.nodes.filter((node) => node.data.isHighlighted).map((node) => ({ id: node.id }));

  if (state === "loading") {
    return (
      <section className="process-story" aria-busy="true" aria-label="Building your process story">
        <p className="eyebrow">{tr("Your work", "Ihre Abläufe")}</p>
        <div className="process-story-skeleton title" />
        {loadingMessage && <p className="process-story-loading-copy">{loadingMessage}</p>}
        <p className="process-story-loading-copy">{tr("Finding the work sequence and checking timing.", "Arbeitsablauf und Zeitangaben werden geprüft.")}</p>
        <div className="process-story-path process-story-skeletons" aria-hidden="true">
          {[1, 2, 3, 4].map((item) => <span className="process-story-skeleton stage" key={item} />)}
        </div>
      </section>
    );
  }

  if (state === "failed") {
    return (
      <StoryMessage
        action={(
          <>
            {errorMessage && (
              <details className="process-story-error-details">
                <summary>{tr("Details", "Details")}</summary>
                <p>{errorMessage}</p>
              </details>
            )}
            {onRetry && <button onClick={onRetry} type="button">{tr("Try again", "Erneut versuchen")}</button>}
          </>
        )}
        title={tr("Traceory could not build this process story", "Traceory konnte diese Prozessübersicht nicht erstellen")}
        tone="danger"
      >
        {tr("Check the selected files or column mapping, then try again.", "Prüfen Sie die ausgewählten Dateien oder Spalten und versuchen Sie es erneut.")}
      </StoryMessage>
    );
  }

  if (state === "empty" || !story) {
    return <StoryMessage title={tr("No process found", "Kein Prozess gefunden")}>{tr("Check the selected columns or choose another file.", "Prüfen Sie die ausgewählten Spalten oder wählen Sie eine andere Datei.")}</StoryMessage>;
  }

  const priorityFinding = story.findings.find((finding) => finding.findingId === story.priorityFindingId) ?? story.findings[0];
  const inferenceReview = priorityFinding ? findingReviews[priorityFinding.findingId] : undefined;
  const businessName = story.title.replace(/ process story$/i, "");
  const localizedStoryTitle = tr(businessName, businessName);
  const analysisPeriod = story.scope.startAt || story.scope.endAt
    ? `${formatStoryDate(story.scope.startAt)} – ${formatStoryDate(story.scope.endAt)}`
    : tr("Dates unavailable", "Zeitraum nicht verfügbar");
  const trustState = state === "degraded"
    ? tr("Review with care", "Mit Sorgfalt prüfen")
    : story.perspective.confirmedByUser
      ? tr("Confirmed setup", "Bestätigte Zuordnung")
      : tr("Mapped file ready", "Zugeordnete Datei bereit");
  const highlightedFindings = [
    ...(priorityFinding ? [priorityFinding] : []),
    ...story.findings.filter((finding) => finding.findingId !== priorityFinding?.findingId),
  ].slice(0, 3);
  const evidenceById = new Map(
    story.findings.flatMap((finding) => finding.evidenceRefs).map((reference) => [reference.evidence_id, reference]),
  );
  const evidenceLabel = (evidenceId: string) => {
    const reference = evidenceById.get(evidenceId);
    const segment = priorityFinding?.segmentConcentration;
    if (segment?.evidenceId === evidenceId) {
      return localeTag().startsWith("de")
        ? `${segment.attribute}: ${segment.value}. ${segment.affectedCaseCount} von ${segment.segmentCaseCount} betroffen (${formatMeasure(segment.affectedRate, "share")} zu ${formatMeasure(segment.baselineRate, "share")} insgesamt).`
        : `${segment.attribute}: ${segment.value}. ${segment.affectedCaseCount} of ${segment.segmentCaseCount} affected (${formatMeasure(segment.affectedRate, "share")} vs ${formatMeasure(segment.baselineRate, "share")} overall).`;
    }
    if (!reference || !localeTag().startsWith("de")) return reference?.label ?? evidenceId;
    if (reference.case_id && reference.value != null) return `${reference.case_id} endete mit ${String(reference.value)}`;
    return tr("Source data", "Quelldaten");
  };
  const orderedStages = [...story.stages].sort((left, right) => left.position - right.position);
  const stagesById = new Map(orderedStages.map((stage) => [stage.stageId, stage]));
  const longestTransition = [...story.transitions]
    .filter((transition) => transition.medianWaitingSeconds != null)
    .sort((left, right) => (right.medianWaitingSeconds ?? 0) - (left.medianWaitingSeconds ?? 0))[0];
  const longestTransitionSource = longestTransition ? stagesById.get(longestTransition.sourceStageId)?.label : null;
  const longestTransitionTarget = longestTransition ? stagesById.get(longestTransition.targetStageId)?.label : null;
  const primaryStages = story.primaryPathStageIds
    .map((stageId) => stagesById.get(stageId))
    .filter((stage): stage is ProcessStoryViewModel["stages"][number] => Boolean(stage));
  const hasPrimaryPath = primaryStages.length > 0;
  const selectedStage = stagesById.get(selectedStageId ?? "") ?? null;
  const selectedFinding = story.findings.find((finding) => finding.findingId === selectedFindingId) ?? null;
  const selectedReview = selectedFinding ? findingReviews[selectedFinding.findingId] : undefined;
  const reviewIsStale = Boolean(selectedReview && selectedReview.finding_algorithm_version !== story.findingAlgorithmVersion);
  const missingFindingReviews = Object.values(findingReviews).filter(
    (review) => !story.findings.some((finding) => finding.findingId === review.finding_id),
  );
  const reusedInferenceFeedback = Object.values(findingReviews).find(
    (review) => review.verdict === "corrected" || review.verdict === "rejected",
  );
  const visibleAffectedCaseIds = selectedFinding
    ? [...new Set([
        ...(selectedCaseId && selectedFinding.affectedCaseIds.includes(selectedCaseId) ? [selectedCaseId] : []),
        ...selectedFinding.affectedCaseIds.slice(0, affectedCaseLimit),
      ])]
    : [];
  const relatedFindings = selectedStage
    ? story.findings.filter((finding) => finding.stageIds.includes(selectedStage.stageId))
    : story.findings;
  const incomingTransitions = selectedStage
    ? story.transitions.filter((transition) => transition.targetStageId === selectedStage.stageId)
    : [];
  const outgoingTransitions = selectedStage
    ? story.transitions.filter((transition) => transition.sourceStageId === selectedStage.stageId)
    : [];

  function findingDestinationHref(screen: "map" | "cases", finding: NonNullable<typeof selectedFinding>): string {
    return buildFindingDestinationHref(story!, screen, finding);
  }

  function selectFinding(findingId: string) {
    storySelection.selectFinding(findingId);
    setAffectedCaseLimit(5);
  }

  function recoverSelection() {
    replaceCurrentRunUrl({ runId: null });
    setAskResetKey((current) => current + 1);
    storySelection.recoverCurrentSelection();
  }

  function formatMeasure(value: number | null, unit: "seconds" | "share"): string {
    if (value == null) return tr("Unavailable", "Nicht verfügbar");
    return unit === "seconds" ? formatSeconds(value) : `${(value * 100).toLocaleString(localeTag(), { maximumFractionDigits: 1 })}%`;
  }

  const reviewPriorityLabel = selectedReview?.priority_source === "ai"
    ? tr("AI prioritized", "Von KI priorisiert")
    : selectedReview?.priority_source === "deterministic_fallback"
      ? tr("Deterministic fallback", "Deterministische Auswahl")
      : tr("Alternative finding", "Alternativer Hinweis");
  const reviewComparison = selectedFinding?.comparison
    ? `${tr("Typical", "Typisch")}: ${formatSeconds(selectedFinding.comparison.typicalMedianWaitingSeconds)} / ${tr("Flagged", "Markiert")}: ${formatSeconds(selectedFinding.comparison.flaggedMedianWaitingSeconds)}`
    : tr("No comparison is available for this finding.", "Für diesen Hinweis ist kein Vergleich verfügbar.");
  const reviewSummaryText = selectedFinding && selectedReview ? [
    "Traceory Review summary",
    `${tr("Process", "Prozess")}: ${localizedStoryTitle}`,
    `${tr("Analysis period", "Analysezeitraum")}: ${analysisPeriod}`,
    `${tr("Finding", "Hinweis")}: ${tr(selectedFinding.title, selectedFinding.titleDe ?? selectedFinding.title)}`,
    `${tr("Priority source", "Prioritätsquelle")}: ${reviewPriorityLabel}`,
    `${tr("Comparison", "Vergleich")}: ${reviewComparison}`,
    `${tr("Affected items", "Betroffene Vorgänge")}: ${selectedFinding.affectedCaseCount.toLocaleString(localeTag())}`,
    `${tr("Representative evidence", "Repräsentativer Nachweis")}: ${selectedFinding.evidenceRefs[0]?.label ?? tr("Unavailable", "Nicht verfügbar")}`,
    `${tr("User note", "Nutzernotiz")}: ${selectedReview.note || tr("None", "Keine")}`,
    `${tr("Next check", "Nächste Prüfung")}: ${selectedReview.next_check}`,
    `${tr("Review after", "Erneut prüfen ab")}: ${selectedReview.review_after}`,
    `${tr("Status", "Status")}: ${selectedReview.status}`,
    `${tr("Expected direction", "Erwartete Richtung")}: ${selectedReview.expected_direction}`,
    ...(selectedReview.user_confirmed_target ? [`${tr("User-confirmed target", "Nutzerbestätigtes Ziel")}: ${selectedReview.user_confirmed_target.value} ${selectedReview.user_confirmed_target.unit}${selectedReview.user_confirmed_target.evidence_reference ? ` (${selectedReview.user_confirmed_target.evidence_reference})` : ""}`] : []),
    `${tr("Baseline", "Ausgangswert")}: ${selectedReview.baseline.metric_reference}; ${selectedReview.baseline.case_count.toLocaleString(localeTag())} ${tr("items", "Vorgänge")}`,
    `${tr("Limitations", "Einschränkungen")}: ${selectedFinding.limitations.join("; ") || tr("None recorded", "Keine erfasst")}`,
    `${tr("Algorithm version", "Algorithmusversion")}: ${selectedReview.finding_algorithm_version}`,
  ].join("\n") : "";
  const reviewExportHref = reviewSummaryText
    ? `data:text/plain;charset=utf-8,${encodeURIComponent(reviewSummaryText)}`
    : "";
  const askPanel = (
    <ProcessStoryAsk
      key={askResetKey}
      selectedCaseId={selectedCaseId}
      selectedFindingId={selectedFindingId}
      selectedStageId={selectedStageId}
      story={story}
    />
  );
  const outcomeItem = "item";
  const outcomeItems = "items";

  return (
    <section className="process-story" aria-label={localizedStoryTitle}>
      {!selectedFinding && priorityFinding && (
        <section className="process-story-lead-ticket" aria-labelledby="process-story-lead-title">
          <header>
            <div>
              <p className="eyebrow">{tr("Check first", "Zuerst prüfen")}</p>
              <h1 id="process-story-lead-title">{tr(priorityFinding.title, priorityFinding.titleDe ?? priorityFinding.title)}</h1>
            </div>
            <span className="process-story-lead-priority">
              {story.priority.source === "ai" ? tr("AI suggested", "Von KI vorgeschlagen") : tr("Evidence ranked", "Nach Belegen priorisiert")}
            </span>
          </header>
          <div className="process-story-lead-grid">
            <article className="observed">
              <span>{tr("Observed in the file", "In der Datei beobachtet")}</span>
              <strong>{tr(priorityFinding.observedFact, priorityFinding.observedFactDe ?? priorityFinding.observedFact)}</strong>
              <small>{priorityFinding.affectedCaseCount.toLocaleString(localeTag())} {tr(priorityFinding.affectedCaseCount === 1 ? outcomeItem : outcomeItems, priorityFinding.affectedCaseCount === 1 ? "Vorgang" : "Vorgänge")}</small>
            </article>
            <article className="inferred">
              <span>{tr("Likely explanation", "Wahrscheinliche Erklärung")}</span>
              <strong>{story.inference?.hypothesis ?? tr("Check the affected work before drawing a conclusion.", "Prüfen Sie die betroffenen Vorgänge, bevor Sie eine Schlussfolgerung ziehen.")}</strong>
              <small>{story.inference ? tr(`Traceory's guess · ${story.inference.confidence} confidence`, `Traceorys Vermutung · ${story.inference.confidence}`) : tr("No AI explanation used", "Keine KI-Erklärung verwendet")}</small>
            </article>
            <article className="action">
              <span>{tr("Recommended next step", "Empfohlener nächster Schritt")}</span>
              <strong>{story.inference?.solutionOptions[0]?.reversibleFirstStep ?? tr("Open a few affected items and compare their recorded steps.", "Öffnen Sie einige betroffene Vorgänge und vergleichen Sie die aufgezeichneten Schritte.")}</strong>
              <small>{tr("Nothing changes automatically.", "Es wird nichts automatisch geändert.")}</small>
            </article>
          </div>
          <div className="process-story-lead-actions">
            <button className="primary-button" onClick={() => selectFinding(priorityFinding.findingId)} type="button">
              {tr(`Review ${priorityFinding.affectedCaseCount.toLocaleString(localeTag())} affected ${outcomeItems}`, `${priorityFinding.affectedCaseCount.toLocaleString(localeTag())} betroffene Vorgänge prüfen`)}
            </button>
            <a className="button-link ghost" href="#process-story-explanation">{tr("Why Traceory suggests this", "Warum Traceory das vorschlägt")}</a>
          </div>
        </section>
      )}

      {!story.inference && !story.terminalOutcomeSummary && <header className="process-story-header">
        <div>
          <p className="eyebrow">{tr("Your work", "Ihre Abläufe")}</p>
          <h1>{localizedStoryTitle}</h1>
          <p>{tr(story.summary, `${orderedStages.length} Schritte wurden in ${story.scope.caseCount.toLocaleString(localeTag())} Vorgängen beobachtet.`)}</p>
          {story.businessContext && (
            <div className="process-story-business-context">
              <span>{tr("Type of work", "Arbeitsart")}</span>
              <strong>{story.businessContext.businessEntity}</strong>
              {story.businessContext.completionActivities.length > 0 && <small>{tr("Finished when", "Erledigt bei")}: {story.businessContext.completionActivities.join(", ")}</small>}
              {story.businessContext.negativeOutcomeActivities.length > 0 && <small>{tr("Unwanted results", "Unerwünschte Ergebnisse")}: {story.businessContext.negativeOutcomeActivities.join(", ")}</small>}
              <small title={story.businessContext.reasoning}>{tr("Guessed from the uploaded history", "Aus den hochgeladenen Daten abgeleitet")} · {story.businessContext.confidence}</small>
            </div>
          )}
        </div>
      </header>}

      {invalidSelection && (
        <StoryMessage
          action={<button onClick={recoverSelection} type="button">{selectedFindingId ? tr("Continue with this issue", "Mit diesem Hinweis fortfahren") : tr("Show the current process", "Aktuellen Prozess anzeigen")}</button>}
          title={tr("This saved link is out of date", "Dieser gespeicherte Link ist veraltet")}
          tone="danger"
        >
          {tr("The issue or item changed. Clear the old selection to continue.", "Problem oder Vorgang haben sich geändert. Löschen Sie die alte Auswahl, um fortzufahren.")}
        </StoryMessage>
      )}

      {!selectedFinding && <section className="process-story-scope-strip" aria-label={tr("Analysis scope", "Analyseumfang")}>
        <span><ListChecks aria-hidden="true" /> <strong>{tr("Period", "Zeitraum")}:</strong> {analysisPeriod}</span>
        <span><Route aria-hidden="true" /> <strong>{tr("Data trust", "Datenstatus")}:</strong> {trustState}</span>
      </section>}

      {!selectedFinding && !story.inference && <section className="process-story-findings" aria-labelledby="process-story-findings-title">
        <header>
          <div>
            <h2 id="process-story-findings-title">{tr("What to check", "Was zu prüfen ist")}</h2>
            <p>{tr("Unusual waits or repeated steps.", "Auffällige Wartezeiten oder Wiederholungen.")}</p>
          </div>
        </header>
        {highlightedFindings.length > 0 ? (
          <div className="process-story-finding-grid">
            {highlightedFindings.map((finding, index) => (
              <article
                className={`${index === 0 ? "primary" : ""}${selectedFindingId === finding.findingId ? " selected" : ""}`.trim()}
                data-selected={selectedFindingId === finding.findingId || undefined}
                key={finding.findingId}
              >
                <span>{index === 0 && <TriangleAlert aria-hidden="true" />}{index === 0
                  ? story.priority.source === "ai"
                    ? tr("Check first", "Zuerst prüfen")
                    : tr("Check first", "Zuerst prüfen")
                  : tr(`Check ${index + 1}`, `Prüfung ${index + 1}`)}</span>
                <h3>{tr(finding.title, finding.titleDe ?? finding.title)}</h3>
                <p>{tr(finding.observedFact, finding.observedFactDe ?? finding.observedFact)}</p>
                {finding.segmentConcentration && (
                  <p className="process-story-segment-signal">
                    <strong>{plainSegmentAttribute(finding.segmentConcentration.attribute)}:</strong> {plainSegmentValue(finding.segmentConcentration.value)} · {formatMeasure(finding.segmentConcentration.affectedRate, "share")} {tr("vs", "zu")} {formatMeasure(finding.segmentConcentration.baselineRate, "share")}
                  </p>
                )}
                {index === 0 && priorityLoading && (
                  <p className="process-story-priority-status" role="status">
                    {tr("Comparing evidence…", "Belege werden verglichen…")}
                  </p>
                )}
                {index === 0 && !priorityLoading && story.priority.reason && (
                  <details className="process-story-priority-reason">
                    <summary className="process-story-help" title={tr("Why first?", "Warum zuerst?")}>
                      <CircleHelp aria-hidden="true" />
                      <span className="sr-only">{tr("Why first?", "Warum zuerst?")}</span>
                    </summary>
                    <p>{story.priority.source === "ai" ? story.priority.reason : tr("Most affected work and strongest evidence.", "Meiste betroffene Vorgänge und stärkste Belege.")}</p>
                  </details>
                )}
                {index === 0 && !priorityLoading && ["failed", "invalid"].includes(story.priority.status) && onRetry && (
                  <button className="ghost" onClick={onRetry} type="button">
                    {tr("Retry AI priority", "KI-Priorisierung erneut versuchen")}
                  </button>
                )}
                <button data-tour={index === 0 ? "primary-finding" : undefined} onClick={() => selectFinding(finding.findingId)} type="button">
                  {selectedFindingId === finding.findingId ? tr("Shown on map", "Auf Karte gezeigt") : tr("Show on map", "Auf Karte zeigen")}
                </button>
              </article>
            ))}
          </div>
        ) : priorityLoading ? (
          <p className="process-story-priority-status" role="status">{tr("Comparing evidence…", "Belege werden verglichen…")}</p>
        ) : (
          <div className="process-story-neutral-finding">
            <strong>{tr("No unusual pattern met the current checks.", "Kein ungewöhnliches Muster erfüllte die aktuellen Prüfkriterien.")}</strong>
            <p>{longestTransition && longestTransitionSource && longestTransitionTarget
              ? tr(
                  `Longest median wait: ${formatSeconds(longestTransition.medianWaitingSeconds)} from ${longestTransitionSource} to ${longestTransitionTarget}.`,
                  `Längste mediane Wartezeit: ${formatSeconds(longestTransition.medianWaitingSeconds)} von ${longestTransitionSource} bis ${longestTransitionTarget}.`,
                )
              : tr(
                  `${story.scope.caseCount.toLocaleString(localeTag())} work items passed through ${story.stages.length.toLocaleString(localeTag())} steps.`,
                  `${story.scope.caseCount.toLocaleString(localeTag())} Vorgänge durchliefen ${story.stages.length.toLocaleString(localeTag())} Schritte.`,
                )}</p>
          </div>
        )}
      </section>}

      {!selectedFinding && <details className="process-story-explanation" id="process-story-explanation">
        <summary>{tr("Explanation, alternatives, and outcome details", "Erklärung, Alternativen und Ergebnisdetails")}</summary>
        <div>
          <StoryInterpretation
            evidenceLabel={evidenceLabel}
            inferenceCorrection={inferenceCorrection}
            inferenceFeedbackError={inferenceFeedbackError}
            inferenceFeedbackState={inferenceFeedbackState}
            inferenceReview={inferenceReview}
            onCorrectionChange={setInferenceCorrection}
            onSaveFeedback={findingReview.saveInferenceFeedback}
            onSelectFinding={selectFinding}
            priorityFinding={priorityFinding}
            reusedInferenceFeedback={reusedInferenceFeedback}
            story={story}
          />
        </div>
      </details>}

      {!selectedFinding && <section className="process-story-map-disclosure" aria-labelledby="process-story-map-disclosure-title">
        <div>
          <p className="eyebrow">{tr("Supporting analysis", "Unterstützende Analyse")}</p>
          <h2 id="process-story-map-disclosure-title">{tr("Need to see the full process?", "Möchten Sie den gesamten Ablauf sehen?")}</h2>
          <p>{tr("Open the map when you need to compare routes or waiting time.", "Öffnen Sie die Karte, wenn Sie Wege oder Wartezeiten vergleichen möchten.")}</p>
        </div>
        <button aria-expanded={showProcessMap} className="ghost" onClick={() => setShowProcessMap((visible) => !visible)} type="button">
          {showProcessMap ? tr("Hide process map", "Prozesskarte ausblenden") : tr("Open process map", "Prozesskarte öffnen")}
        </button>
      </section>}

      {showProcessMap && !selectedFindingId && <section className={`process-story-flow${selectedFinding ? " has-selection" : ""}`} aria-labelledby="process-story-flow-title">
        <header className="process-story-flow-header">
          <div>
            <h2 id="process-story-flow-title">{tr("How work moves", "Arbeitsablauf")}</h2>
            {selectedFinding && (
              <button className="ghost process-story-show-all" onClick={storySelection.showFullProcess} type="button">
                <RotateCcw aria-hidden="true" />
                {tr("Show full process", "Gesamten Prozess anzeigen")}
              </button>
            )}
          </div>
          <div className="process-story-map-controls" aria-label={tr("Process map controls", "Steuerung der Prozesskarte")}>
            <div className="segmented">
              <button aria-pressed={processMapMetric === "frequency"} onClick={() => setProcessMapMetric("frequency")} type="button">{tr("Frequency", "Häufigkeit")}</button>
              <button aria-pressed={processMapMetric === "performance"} onClick={() => setProcessMapMetric("performance")} type="button">{tr("Waiting time", "Wartezeit")}</button>
            </div>
            {selectedFinding && <small>{tr("Selected issue highlighted.", "Ausgewähltes Problem hervorgehoben.")}</small>}
          </div>
        </header>
        <div className="process-story-map">
          {!processMap && !mapError && <p role="status">{tr("Building the process map…", "Prozesskarte wird erstellt…")}</p>}
          {mapView.nodes.length > 0 && (
            <ReactFlow
              edges={mapView.flowEdges}
              edgesFocusable={false}
              edgeTypes={edgeTypes}
              fitView
              fitViewOptions={{
                maxZoom: 1.25,
                minZoom: 0.6,
                nodes: focusedMapNodes.length > 1 ? focusedMapNodes : undefined,
                padding: selectedFinding ? 0.16 : 0.08,
              }}
              key={`${processMapMetric}-${selectedFindingId ?? "all"}-${mapView.nodes.length}-${mapView.flowEdges.length}`}
              minZoom={0.6}
              nodes={storyMapNodes}
              nodesConnectable={false}
              nodesDraggable={false}
              nodesFocusable={false}
              nodeTypes={nodeTypes}
              preventScrolling={false}
              proOptions={{ hideAttribution: true }}
              zoomOnScroll={false}
            >
              <ProcessMapViewportBridge />
              <Background />
              <Controls />
            </ReactFlow>
          )}
          {mapError && hasPrimaryPath && (
            <ol className="process-story-path" aria-label={tr("Representative process route", "Repräsentative Prozessroute")}>
              {primaryStages.map((stage) => <li key={stage.stageId}><button onClick={() => storySelection.selectStage(stage.stageId)} type="button">{stage.label}</button></li>)}
            </ol>
          )}
          {mapError && !hasPrimaryPath && <StoryError message={mapError} />}
        </div>
      </section>}
        {showProcessMap && !selectedFindingId && selectedFinding?.comparison && focusedStageLabels.length > 1 && (
          <section className="process-story-comparison" aria-label={tr("Typical and flagged item comparison", "Vergleich typischer und markierter Vorgänge")}>
            <div>
              <p className="eyebrow">{tr("Selected signal", "Ausgewählter Hinweis")}</p>
              <h3>{tr("Typical items compared with flagged items", "Typische und markierte Vorgänge im Vergleich")}</h3>
            </div>
            <div className="process-story-comparison-grid">
              <article>
                <span>{tr("Typical items", "Typische Vorgänge")}</span>
                <p className="process-story-comparison-metric"><strong>{formatSeconds(selectedFinding.comparison.typicalMedianWaitingSeconds)}</strong><span>{tr("Median wait", "Median der Wartezeit")}</span></p>
                <div className="process-story-mini-path"><b>{focusedStageLabels[0]}</b><i aria-hidden="true">→</i><b>{focusedStageLabels[1]}</b></div>
                <p className="process-story-comparison-count"><strong>{selectedFinding.comparison.typicalCaseCount.toLocaleString(localeTag())}</strong> {tr("items", "Vorgänge")}</p>
              </article>
              <article className="flagged">
                <span>{tr("Flagged items", "Markierte Vorgänge")}</span>
                <p className="process-story-comparison-metric"><strong>{formatSeconds(selectedFinding.comparison.flaggedMedianWaitingSeconds)}</strong><span>{tr("Median wait", "Median der Wartezeit")}</span></p>
                <div className="process-story-mini-path"><b>{focusedStageLabels[0]}</b><i aria-hidden="true">→</i><b>{focusedStageLabels[1]}</b></div>
                <p className="process-story-comparison-count"><strong>{selectedFinding.comparison.flaggedCaseCount.toLocaleString(localeTag())}</strong> {tr("items", "Vorgänge")}</p>
              </article>
            </div>
            <small>{tr(`Flagged means the wait crossed the ${formatSeconds(selectedFinding.comparison.reviewThresholdSeconds)} review threshold, not that a service target was missed.`, `Markiert bedeutet, dass die Wartezeit die Prüfschwelle von ${formatSeconds(selectedFinding.comparison.reviewThresholdSeconds)} überschritten hat, nicht dass ein Serviceziel verfehlt wurde.`)}</small>
          </section>
        )}

      {selectedStage && !selectedFinding && (
        <section className="process-story-panel" aria-labelledby="selected-stage-title">
          <div className="process-story-panel-header">
            <div>
              <p className="eyebrow">{tr("Selected stage", "Ausgewählter Schritt")}</p>
              <h2 id="selected-stage-title">{selectedStage.label}</h2>
            </div>
            <button className="ghost" onClick={() => storySelection.close("stage")} type="button">{tr("Close", "Schließen")}</button>
          </div>
          <p>{selectedStage.caseCount.toLocaleString(localeTag())} {tr("items reached this step.", "Vorgänge erreichten diesen Schritt.")}</p>
          <div className="process-story-stage-connections">
            <div>
              <h3>{tr("Arrives from", "Kommt von")}</h3>
              {incomingTransitions.length > 0 ? incomingTransitions.map((transition) => (
                <p key={transition.transitionId}>
                  <strong>{stagesById.get(transition.sourceStageId)?.label ?? tr("Unknown step", "Unbekannter Schritt")}</strong>
                  <span>{transition.caseCount.toLocaleString(localeTag())} {tr("items", "Vorgänge")} · {tr("typical wait", "typische Wartezeit")} {formatSeconds(transition.medianWaitingSeconds)}</span>
                </p>
              )) : <p>{tr("No preceding step was observed.", "Kein vorheriger Schritt wurde beobachtet.")}</p>}
            </div>
            <div>
              <h3>{tr("Continues to", "Geht weiter zu")}</h3>
              {outgoingTransitions.length > 0 ? outgoingTransitions.map((transition) => (
                <p key={transition.transitionId}>
                  <strong>{stagesById.get(transition.targetStageId)?.label ?? tr("Unknown step", "Unbekannter Schritt")}</strong>
                  <span>{transition.caseCount.toLocaleString(localeTag())} {tr("items", "Vorgänge")} · {tr("typical wait", "typische Wartezeit")} {formatSeconds(transition.medianWaitingSeconds)}</span>
                </p>
              )) : <p>{tr("No following step was observed.", "Kein nachfolgender Schritt wurde beobachtet.")}</p>}
            </div>
          </div>
          {relatedFindings.length > 0 ? (
            <div className="process-story-list" aria-label="Related findings">
              {relatedFindings.map((finding) => (
                <button className="process-story-list-item" key={finding.findingId} onClick={() => selectFinding(finding.findingId)} type="button">
                  <strong>{tr(finding.title, finding.titleDe ?? finding.title)}</strong>
                  <span>{finding.affectedCaseCount.toLocaleString(localeTag())} {tr("affected items", "betroffene Vorgänge")}</span>
                </button>
              ))}
            </div>
          ) : <p>{tr("No evidence-backed finding is linked to this stage yet.", "Mit diesem Schritt ist noch kein belegter Befund verknüpft.")}</p>}
        </section>
      )}

      {selectedFinding && (
        <section className="process-story-panel" id="selected-finding" aria-labelledby="selected-finding-title">
          <div className="process-story-panel-header">
            <div>
              <p className="eyebrow">{tr("What we found", "Was wir gefunden haben")}</p>
              <h2 id="selected-finding-title">{tr(selectedFinding.title, selectedFinding.titleDe ?? selectedFinding.title)}</h2>
            </div>
            <button className="ghost" onClick={storySelection.showFullProcess} type="button">{tr("Back to issues", "Zurück zu den Problemen")}</button>
          </div>
          <p className="process-story-finding-fact">{tr(selectedFinding.observedFact, selectedFinding.observedFactDe ?? selectedFinding.observedFact)}</p>
          {selectedFinding.segmentConcentration && (
            <p className="process-story-segment-signal">
              <strong>{tr("Where it appears more often", "Wo es häufiger auftritt")}:</strong> {plainSegmentAttribute(selectedFinding.segmentConcentration.attribute)}: {plainSegmentValue(selectedFinding.segmentConcentration.value)}. {selectedFinding.segmentConcentration.affectedCaseCount.toLocaleString(localeTag())} {tr("of", "von")} {selectedFinding.segmentConcentration.segmentCaseCount.toLocaleString(localeTag())} {tr("were affected", "waren betroffen")} · {formatMeasure(selectedFinding.segmentConcentration.affectedRate, "share")} {tr("vs", "zu")} {formatMeasure(selectedFinding.segmentConcentration.baselineRate, "share")} {tr("overall", "insgesamt")}.
            </p>
          )}
          <p className="process-story-panel-note">{tr(...findingReviewNotes[selectedFinding.findingType])}</p>
          {selectedFinding.limitations.length > 0 && (
            <details className="process-story-calculation">
              <summary>{tr("How this was calculated", "So wurde gerechnet")}</summary>
              <ul>{selectedFinding.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}</ul>
            </details>
          )}

          <nav className="process-story-context-actions" aria-label={tr("Finding actions", "Aktionen zum Hinweis")}>
            <a className="button-link" href={findingDestinationHref("map", selectedFinding)}>{tr("See what differs", "Unterschiede ansehen")}</a>
            <a className="button-link" data-tour="affected-items" href={findingDestinationHref("cases", selectedFinding)}>{tr(`Open all ${selectedFinding.affectedCaseCount.toLocaleString(localeTag())} affected ${outcomeItems}`, `Alle ${selectedFinding.affectedCaseCount.toLocaleString(localeTag())} betroffenen Vorgänge öffnen`)}</a>
            <a aria-keyshortcuts="/" className="button-link ghost" href="#process-story-ask">{tr("Ask about this issue", "Zu diesem Problem fragen")}</a>
          </nav>

          {!story.journeyId.startsWith("log:") && (
            <details className="process-story-review" key={selectedFinding.findingId} open={Boolean(selectedReview)}>
              <summary>{selectedReview ? tr("Saved for later", "Für später gespeichert") : tr("Save for later", "Für später speichern")}</summary>
              {reviewIsStale && (
                <p className="process-story-review-warning" role="alert">
                  {tr("The result changed. Check it and save again. Your note is still here.", "Das Ergebnis hat sich geändert. Prüfen und speichern Sie es erneut. Ihre Notiz bleibt erhalten.")}
                </p>
              )}
              {reviewError && <StoryError message={reviewError} />}
              <form className="process-story-review-form" onSubmit={(event) => { event.preventDefault(); void findingReview.persist(); }}>
                <label>
                  <span>{tr("Status", "Status")}</span>
                  <select value={reviewDraft.status} onChange={(event) => setReviewDraft((draft) => ({ ...draft, status: event.target.value as FindingReviewRequest["status"] }))}>
                    <option value="new">{tr("New", "Neu")}</option>
                    <option value="reviewing">{tr("Reviewing", "In Prüfung")}</option>
                    <option value="explained">{tr("Explained", "Erklärt")}</option>
                    <option value="improvement_candidate">{tr("Improvement idea", "Verbesserungsidee")}</option>
                  </select>
                </label>
                <label className="process-story-review-wide">
                  <span>{tr("Note", "Notiz")} <small>{tr("Your words", "Ihre Eingabe")}</small></span>
                  <textarea maxLength={2000} value={reviewDraft.note} onChange={(event) => setReviewDraft((draft) => ({ ...draft, note: event.target.value }))} />
                </label>
                <label className="process-story-review-wide">
                  <span>{tr("What will you check next?", "Was prüfen Sie als Nächstes?")}</span>
                  <input maxLength={500} required value={reviewDraft.next_check} onChange={(event) => setReviewDraft((draft) => ({ ...draft, next_check: event.target.value }))} />
                </label>
                <label>
                  <span>{tr("Review after", "Erneut prüfen ab")}</span>
                  <input required type="date" value={reviewDraft.review_after} onInput={(event) => {
                    const value = event.currentTarget.value;
                    setReviewDraft((draft) => ({ ...draft, review_after: value }));
                  }} />
                </label>
                <label>
                  <span>{tr("Expected direction", "Erwartete Richtung")}</span>
                  <select value={reviewDraft.expected_direction} onChange={(event) => setReviewDraft((draft) => ({ ...draft, expected_direction: event.target.value as FindingReviewRequest["expected_direction"] }))}>
                    <option value="unknown">{tr("Not confirmed", "Nicht bestätigt")}</option>
                    <option value="decrease">{tr("Decrease", "Sinken")}</option>
                    <option value="increase">{tr("Increase", "Steigen")}</option>
                    <option value="maintain">{tr("Maintain", "Beibehalten")}</option>
                  </select>
                </label>
                <details className="process-story-review-target process-story-review-wide">
                  <summary>{tr("Add a target (optional)", "Ziel hinzufügen (optional)")}</summary>
                  <div>
                    <label><span>{tr("Value", "Wert")}</span><input value={reviewDraft.user_confirmed_target?.value ?? ""} onChange={(event) => findingReview.updateTarget("value", event.target.value)} /></label>
                    <label><span>{tr("Unit", "Einheit")}</span><input value={reviewDraft.user_confirmed_target?.unit ?? ""} onChange={(event) => findingReview.updateTarget("unit", event.target.value)} /></label>
                    <label><span>{tr("Where did this target come from?", "Woher kommt dieses Ziel?")}</span><input value={reviewDraft.user_confirmed_target?.evidence_reference ?? ""} onChange={(event) => findingReview.updateTarget("evidence_reference", event.target.value)} /></label>
                  </div>
                </details>
                <div className="process-story-review-actions process-story-review-wide">
                  <button disabled={reviewState === "saving" || !reviewDraft.next_check.trim() || !reviewDraft.review_after} type="submit">{reviewState === "saving" ? tr("Saving…", "Wird gespeichert…") : tr("Save", "Speichern")}</button>
                  {selectedReview && <button className="ghost" disabled={reviewState === "saving"} onClick={() => void findingReview.remove()} type="button">{tr("Remove", "Löschen")}</button>}
                </div>
              </form>

              {selectedReview && (
                <article className="process-story-review-summary" aria-label={tr("Review summary", "Prüfzusammenfassung")}>
                  <p className="eyebrow">{tr("Review summary", "Prüfzusammenfassung")}</p>
                  <h3>{tr(selectedFinding.title, selectedFinding.titleDe ?? selectedFinding.title)}</h3>
                  <dl>
                    <div><dt>{tr("Why shown first", "Warum zuerst gezeigt")}</dt><dd>{reviewPriorityLabel}</dd></div>
                    <div><dt>{tr("Usual / affected", "Üblich / betroffen")}</dt><dd>{reviewComparison}</dd></div>
                    <div><dt>{tr("Affected", "Betroffen")}</dt><dd>{selectedFinding.affectedCaseCount.toLocaleString(localeTag())} {tr("items", "Vorgänge")}</dd></div>
                    <div><dt>{tr("Next check", "Nächste Prüfung")}</dt><dd>{selectedReview.next_check}</dd></div>
                    <div><dt>{tr("Review after", "Erneut prüfen ab")}</dt><dd>{selectedReview.review_after}</dd></div>
                    <div><dt>{tr("Status", "Status")}</dt><dd>{selectedReview.status}</dd></div>
                    <div><dt>{tr("Expected direction", "Erwartete Richtung")}</dt><dd>{selectedReview.expected_direction}</dd></div>
                    {selectedReview.user_confirmed_target && <div><dt>{tr("Confirmed target", "Bestätigtes Ziel")}</dt><dd>{selectedReview.user_confirmed_target.value} {selectedReview.user_confirmed_target.unit}</dd></div>}
                    <div><dt>{tr("Baseline", "Ausgangswert")}</dt><dd>{selectedReview.baseline.case_count.toLocaleString(localeTag())} {tr("items", "Vorgänge")} · {selectedReview.baseline.metric_reference}</dd></div>
                  </dl>
                  {selectedReview.note && <p><strong>{tr("User note", "Nutzernotiz")}:</strong> {selectedReview.note}</p>}
                  <p><strong>{tr("Example source row", "Beispiel aus den Quelldaten")}:</strong> {selectedFinding.evidenceRefs[0]?.label ?? tr("Unavailable", "Nicht verfügbar")}</p>
                  <p><strong>{tr("What the data cannot show", "Was die Daten nicht zeigen")}:</strong> {selectedFinding.limitations.join("; ") || tr("Nothing noted", "Keine Hinweise")}</p>
                  <div className="process-story-review-actions">
                    <a className="button-link ghost" download={`${selectedFinding.findingId}-review-summary.txt`} href={reviewExportHref}>{tr("Export notes", "Notizen exportieren")}</a>
                    <button className="ghost" onClick={() => window.print()} type="button">{tr("Print or save PDF", "Drucken oder als PDF speichern")}</button>
                  </div>
                </article>
              )}
              {selectedReview && (
                <details className="process-story-remeasure">
                  <summary>{tr("Check later data", "Spätere Daten prüfen")}</summary>
                  <p>{tr("Choose later data. Traceory checks that the comparison is valid.", "Wählen Sie spätere Daten. Traceory prüft, ob der Vergleich gültig ist.")}</p>
                  {remeasureError && <StoryError message={remeasureError} />}
                  {followupLogs.length > 0 ? (
                    <div className="process-story-remeasure-controls">
                      <label>
                        <span>{tr("Later data", "Spätere Daten")}</span>
                        <select value={followupLogId} onChange={(event) => { setFollowupLogId(event.target.value); findingReview.clearRemeasurement(); }}>
                          <option value="">{tr("Choose a generated work file", "Erzeugte Arbeitsdatei auswählen")}</option>
                          {followupLogs.map((log) => <option key={log.log_id} value={log.log_id}>{log.original_filename} · {formatStoryDate(log.created_at)}</option>)}
                        </select>
                      </label>
                      <button disabled={!followupLogId || remeasureState === "loading"} onClick={() => void findingReview.compareWithLaterData()} type="button">
                        {remeasureState === "loading" ? tr("Checking…", "Prüfung läuft…") : tr("Check change", "Änderung prüfen")}
                      </button>
                    </div>
                  ) : <p>{tr("No other generated work file is available yet.", "Es ist noch keine weitere erzeugte Arbeitsdatei verfügbar.")}</p>}
                  {remeasurement && (
                    <article className={`process-story-remeasure-result ${remeasurement.status}`} aria-live="polite">
                      <h4>{remeasurement.status === "comparable"
                        ? tr(`The measure ${remeasurement.direction}.`, `Der Messwert hat sich ${remeasurement.direction === "increased" ? "erhöht" : remeasurement.direction === "decreased" ? "verringert" : "nicht verändert"}.`)
                        : remeasurement.status === "missing"
                          ? tr("The same issue was not found.", "Dasselbe Problem wurde nicht gefunden.")
                          : tr("These data sets cannot be compared.", "Diese Datensätze lassen sich nicht vergleichen.")}</h4>
                      {remeasurement.reason && <p>{remeasurement.reason}</p>}
                      {remeasurement.followup && (
                        <div className="process-story-remeasure-grid">
                          <section>
                            <span>{tr("Before", "Vorher")}</span>
                            <strong>{formatMeasure(remeasurement.baseline.value, remeasurement.baseline.unit)}</strong>
                            <small>{remeasurement.baseline.population_count.toLocaleString(localeTag())} {tr("items", "Vorgänge")} · {formatStoryDate(remeasurement.baseline.start_at)} – {formatStoryDate(remeasurement.baseline.end_at)}</small>
                          </section>
                          <section>
                            <span>{tr("Later", "Später")}</span>
                            <strong>{formatMeasure(remeasurement.followup.value, remeasurement.followup.unit)}</strong>
                            <small>{remeasurement.followup.population_count.toLocaleString(localeTag())} {tr("items", "Vorgänge")} · {formatStoryDate(remeasurement.followup.start_at)} – {formatStoryDate(remeasurement.followup.end_at)}</small>
                          </section>
                        </div>
                      )}
                      {remeasurement.status === "comparable" && remeasurement.absolute_change != null && (
                        <p className="process-story-remeasure-delta">
                          <strong>{tr("Change", "Änderung")}:</strong> {remeasurement.baseline.unit === "seconds"
                            ? `${remeasurement.absolute_change > 0 ? "+" : "−"}${formatSeconds(Math.abs(remeasurement.absolute_change))}`
                            : `${remeasurement.absolute_change > 0 ? "+" : ""}${(remeasurement.absolute_change * 100).toLocaleString(localeTag(), { maximumFractionDigits: 1 })} ${tr("percentage points", "Prozentpunkte")}`}
                          {remeasurement.percentage_change != null && ` (${remeasurement.percentage_change > 0 ? "+" : ""}${remeasurement.percentage_change.toLocaleString(localeTag(), { maximumFractionDigits: 1 })}%)`}
                          {remeasurement.assessment === "improved" && ` · ${tr("Moved in the confirmed desired direction", "In die bestätigte gewünschte Richtung bewegt")}`}
                        </p>
                      )}
                      <details>
                        <summary>{tr("How this was measured", "So wurde gemessen")}</summary>
                        <p><strong>{tr("Baseline evidence", "Nachweise zum Ausgangswert")}:</strong> {remeasurement.baseline.evidence_refs.map((item) => item.label).join("; ") || tr("No representative row is available.", "Keine repräsentative Zeile verfügbar.")}</p>
                        {remeasurement.followup && <p><strong>{tr("Follow-up evidence", "Nachweise zur Folgemessung")}:</strong> {remeasurement.followup.evidence_refs.map((item) => item.label).join("; ") || tr("No representative row is available.", "Keine repräsentative Zeile verfügbar.")}</p>}
                        <ul>{remeasurement.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
                      </details>
                    </article>
                  )}
                </details>
              )}
            </details>
          )}

          <div className="process-story-evidence-heading">
            <p className="eyebrow">{tr("Evidence trail", "Nachweiskette")}</p>
            <h3 id="finding-evidence-title">{tr(`Affected ${outcomeItems}`, "Betroffene Vorgänge")} ({selectedFinding.affectedCaseCount.toLocaleString(localeTag())})</h3>
            <p>{tr("Open an item to see its recorded steps and exact source rows.", "Öffnen Sie einen Vorgang, um Schritte und genaue Quellzeilen zu sehen.")}</p>
          </div>
          <div className="process-story-list" id="finding-evidence" aria-labelledby="finding-evidence-title">
            {visibleAffectedCaseIds.map((caseId) => (
              <div className="process-story-list-entry" key={caseId}>
                <button
                  aria-expanded={selectedCaseId === caseId}
                  aria-pressed={selectedCaseId === caseId}
                  className="process-story-list-item"
                  onClick={() => storySelection.selectCase(caseId)}
                  type="button"
                >
                  <strong>{caseId}</strong>
                  <span>{selectedCaseId === caseId ? tr("Opened below", "Unten geöffnet") : tr("Open steps and source rows", "Schritte und Quelldaten öffnen")}</span>
                </button>
                {selectedCaseId === caseId && (
                  <section className="process-story-case" aria-live="polite" aria-labelledby="selected-case-title">
                    <h3 id="selected-case-title">{selectedCaseId}</h3>
                    {caseError && <StoryError message={caseError} />}
                    {!caseError && !caseDetail && <p>{tr("Loading steps…", "Schritte werden geladen…")}</p>}
                    {caseDetail && (
                      <>
                        <p>{caseDetail.event_count.toLocaleString(localeTag())} {tr("recorded steps", "aufgezeichnete Schritte")}</p>
                        <ol className="process-story-event-list">
                          {caseDetail.events.map((event, index) => <li key={`${event.activity}-${event.timestamp ?? ""}-${index}`}>{event.activity}{event.timestamp ? ` · ${event.timestamp}` : ""}</li>)}
                        </ol>
                      </>
                    )}
                    <h3>{tr("Source rows", "Quellzeilen")}</h3>
                    {visibleEvidence.length > 0 ? (
                      <div className="process-story-list">
                        {visibleEvidence.map((reference) => {
                          const available = reference.source_type === "event_log" && reference.source_log_id && reference.source_row_number;
                          return (
                            <button className="process-story-list-item" disabled={!available} key={sourceReferenceKey(reference)} onClick={() => storySelection.selectSource(reference)} type="button">
                              <strong>{reference.label}</strong>
                              <span>{available ? `${reference.source_filename ?? tr("Source file", "Quelldatei")}, ${tr("row", "Zeile")} ${reference.source_row_number}` : tr("Source row unavailable", "Quellzeile nicht verfügbar")}</span>
                            </button>
                          );
                        })}
                      </div>
                    ) : <p>{tr("No source row is available.", "Keine Quellzeile verfügbar.")}</p>}
                    {sourceReference && (
                      <section className="process-story-source" aria-live="polite" aria-labelledby="source-row-title">
                        <div className="process-story-panel-header">
                          <h3 id="source-row-title">{tr("Source row", "Quellzeile")}</h3>
                          <button className="ghost" onClick={() => storySelection.close("source")} type="button">{tr("Back", "Zurück")}</button>
                        </div>
                        {sourceError && <StoryError message={sourceError} />}
                        {!sourceError && !sourceRow && <p>{tr("Loading source row…", "Quellzeile wird geladen…")}</p>}
                        {sourceRow && (
                          <>
                            <p>{sourceRow.filename}, {tr("row", "Zeile")} {sourceRow.source_row_number}</p>
                            <dl className="process-story-source-values">
                              {Object.entries(sourceRow.values).map(([column, value]) => <div key={column}><dt>{column}</dt><dd>{String(value ?? "")}</dd></div>)}
                            </dl>
                          </>
                        )}
                      </section>
                    )}
                  </section>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {selectedFinding && askPanel}

      {missingFindingReviews.length > 0 && (
        <section className="process-story-review-warning" role="alert">
          <h2>{tr("Earlier feedback needs review", "Früheres Feedback prüfen")}</h2>
          {missingFindingReviews.map((review) => (
            <article key={review.finding_id}>
              <strong>{review.verdict === "plausible" || review.verdict === "confirmed"
                ? tr("Current data no longer supports an interpretation you marked as likely right in the same way.", "Die aktuellen Daten stützen eine zuvor als wahrscheinlich richtig markierte Interpretation nicht mehr auf dieselbe Weise.")
                : tr("A saved issue is no longer in the current results.", "Ein gespeichertes Problem ist nicht mehr in den aktuellen Ergebnissen enthalten.")}</strong>
              <p>{review.note || review.next_check}</p>
            </article>
          ))}
        </section>
      )}

      {story.limitations.length > 0 && (
        <details className="process-story-limitations">
          <summary>{state === "degraded" ? tr("Check these results", "Diese Ergebnisse prüfen") : tr("What the data cannot tell us", "Was die Daten nicht zeigen")}</summary>
          <div>
            <ul>{story.limitations.map((limitation) => <li key={limitation.code}>{limitation.message}</li>)}</ul>
          </div>
        </details>
      )}

      {!selectedFinding && askPanel}
    </section>
  );
}
