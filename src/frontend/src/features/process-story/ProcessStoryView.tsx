import { useEffect, useMemo, useState } from "react";
import { getCaseDetail } from "../../api/cases";
import { getSourceRow } from "../../api/logs";
import { submitRuntimeQuery } from "../../api/runtime";
import { getRunEvents } from "../../api/runs";
import { useRunPolling } from "../../hooks/useRunPolling";
import { localeTag, tr } from "../../locale";
import type { CaseDetailResponse, RunEvent, SourceRowResponse } from "../../types/api";
import type { ProcessStoryViewModel } from "./adapter";

export type ProcessStoryDisplayState = "ready" | "loading" | "empty" | "degraded" | "failed";

type ProcessStoryViewProps = {
  story?: ProcessStoryViewModel;
  state?: ProcessStoryDisplayState;
  errorMessage?: string;
  onRetry?: () => void;
  loadingMessage?: string;
};

function stagePositionLabel(stage: ProcessStoryViewModel["stages"][number], index: number, total: number): string {
  if (index === 0) return tr("Start", "Start");
  if (stage.isStart) return `${tr("Step", "Schritt")} ${index + 1} · ${tr("some cases start here", "einige Fälle starten hier")}`;
  if (stage.isEnd && index < total - 1) return `${tr("Step", "Schritt")} ${index + 1} · ${tr("some cases end here", "einige Fälle enden hier")}`;
  return stage.isEnd ? tr("End", "Ende") : `${tr("Step", "Schritt")} ${index + 1}`;
}

function StoryMessage({ title, children, tone = "neutral", action }: { title: string; children: React.ReactNode; tone?: "neutral" | "danger"; action?: React.ReactNode }) {
  return (
    <section className={`process-story-message ${tone}`} aria-live={tone === "danger" ? "assertive" : "polite"}>
      <h2>{title}</h2>
      <p>{children}</p>
      {action}
    </section>
  );
}

function StoryError({ message }: { message: string }) {
  return (
    <div className="process-story-compact-error" role="alert">
      <strong>{tr("Could not load this", "Dieser Inhalt konnte nicht geladen werden")}</strong>
      <details>
        <summary>{tr("Details", "Details")}</summary>
        <p>{message}</p>
      </details>
    </div>
  );
}

type EvidenceRef = ProcessStoryViewModel["findings"][number]["evidenceRefs"][number];

function sourceReferenceKey(reference: EvidenceRef): string {
  return `${reference.source_log_id ?? ""}:${reference.source_row_number ?? ""}`;
}

type StorySelectionKind = "stage" | "finding" | "case" | "source";

function updateStorySelection(kind?: StorySelectionKind, id?: string): void {
  const params = new URLSearchParams(window.location.search);
  for (const key of ["stage", "finding", "case", "source"]) params.delete(key);
  if (kind && id) params.set(kind, id);
  window.history.pushState({}, "", `${window.location.pathname}?${params.toString()}${window.location.hash}`);
}

type ConversationMessage = {
  role: "user" | "assistant";
  text: string;
  runId?: string;
};

type AskPhase = "Plan" | "Evidence" | "Answer";

function hasCompletedActivity(events: RunEvent[], activities: string[]): boolean {
  return events.some((event) => event.status === "completed" && activities.includes(event.activity));
}

function phaseStatus(phase: AskPhase, events: RunEvent[], lifecycleStatus?: string): "waiting" | "active" | "complete" | "failed" {
  const activities = phase === "Plan"
    ? ["Full MCP-backed flow started"]
    : phase === "Evidence"
      ? ["MCP tool called", "MCP evidence collection completed", "RAG policy retrieved"]
      : ["Initial answer extracted", "Final answer composer completed", "Runtime completed"];
  if (hasCompletedActivity(events, activities)) return "complete";
  if (lifecycleStatus === "failed") return phase === "Answer" ? "failed" : "waiting";
  if (lifecycleStatus === "running" && phase === "Plan" && events.length === 0) return "active";
  return "waiting";
}

export function ProcessStoryView({ story, state = "ready", errorMessage, onRetry, loadingMessage }: ProcessStoryViewProps) {
  const [selectedStageId, setSelectedStageId] = useState<string | null>(null);
  const [selectedFindingId, setSelectedFindingId] = useState<string | null>(null);
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);
  const [caseDetail, setCaseDetail] = useState<CaseDetailResponse | null>(null);
  const [caseError, setCaseError] = useState("");
  const [sourceReference, setSourceReference] = useState<EvidenceRef | null>(null);
  const [sourceRow, setSourceRow] = useState<SourceRowResponse | null>(null);
  const [sourceError, setSourceError] = useState("");
  const [question, setQuestion] = useState("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [conversation, setConversation] = useState<ConversationMessage[]>([]);
  const [runtimeRunId, setRuntimeRunId] = useState<string | null>(null);
  const [runtimeEvents, setRuntimeEvents] = useState<RunEvent[]>([]);
  const [runtimeError, setRuntimeError] = useState("");
  const polledRun = useRunPolling(runtimeRunId);

  useEffect(() => {
    if (!story) return;

    const syncSelection = () => {
      const params = new URLSearchParams(window.location.search);
      const sourceKey = params.get("source");
      const caseId = params.get("case");
      const findingId = params.get("finding");
      const stageId = params.get("stage");
      const source = sourceKey
        ? story.findings.flatMap((finding) => finding.evidenceRefs).find((reference) => sourceReferenceKey(reference) === sourceKey) ?? null
        : null;
      const finding = source
        ? story.findings.find((item) => item.evidenceRefs.includes(source)) ?? null
        : caseId
          ? story.findings.find((item) => item.affectedCaseIds.includes(caseId)) ?? null
          : story.findings.find((item) => item.findingId === findingId) ?? null;

      setSourceReference(source);
      setSelectedCaseId(source?.case_id ?? caseId);
      setSelectedFindingId(finding?.findingId ?? null);
      setSelectedStageId(finding?.stageIds[0] ?? stageId);
    };

    syncSelection();
    window.addEventListener("popstate", syncSelection);
    return () => window.removeEventListener("popstate", syncSelection);
  }, [story?.journeyId]);

  useEffect(() => {
    if (!story || !selectedCaseId) {
      setCaseDetail(null);
      setCaseError("");
      return;
    }

    let current = true;
    setCaseDetail(null);
    setCaseError("");
    getCaseDetail(story.generatedLogId, selectedCaseId)
      .then((detail) => { if (current) setCaseDetail(detail); })
      .catch((error: unknown) => {
        if (current) setCaseError(error instanceof Error ? error.message : "This case could not be loaded.");
      });
    return () => { current = false; };
  }, [selectedCaseId, story]);

  useEffect(() => {
    if (!runtimeRunId) {
      setRuntimeEvents([]);
      return;
    }

    let current = true;
    getRunEvents(runtimeRunId)
      .then((response) => { if (current) setRuntimeEvents(response.events); })
      .catch((error: unknown) => {
        if (current) setRuntimeError(error instanceof Error ? error.message : "Run events could not be loaded.");
      });
    return () => { current = false; };
  }, [polledRun.run, runtimeRunId]);

  useEffect(() => {
    const run = polledRun.run;
    if (!run || run.run_id !== runtimeRunId || (run.lifecycle_status !== "completed" && run.lifecycle_status !== "failed")) return;
    const text = run.answer ?? run.error?.message ?? "The analysis finished without an answer.";
    setConversation((messages) => messages.some((message) => message.role === "assistant" && message.runId === run.run_id)
      ? messages
      : [...messages, { role: "assistant", text, runId: run.run_id }]);
  }, [polledRun.run, runtimeRunId]);

  useEffect(() => {
    if (!sourceReference?.source_log_id || !sourceReference.source_row_number) {
      setSourceRow(null);
      setSourceError("");
      return;
    }

    let current = true;
    setSourceRow(null);
    setSourceError("");
    getSourceRow(sourceReference.source_log_id, sourceReference.source_row_number)
      .then((row) => { if (current) setSourceRow(row); })
      .catch((error: unknown) => {
        if (current) setSourceError(error instanceof Error ? error.message : "This source row could not be loaded.");
      });
    return () => { current = false; };
  }, [sourceReference]);

  useEffect(() => {
    const closePanel = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      if (sourceReference) {
        updateStorySelection("case", selectedCaseId ?? undefined);
        setSourceReference(null);
      } else if (selectedCaseId) {
        updateStorySelection("finding", selectedFindingId ?? undefined);
        setSelectedCaseId(null);
      } else if (selectedFindingId) {
        updateStorySelection("stage", selectedStageId ?? undefined);
        setSelectedFindingId(null);
      } else if (selectedStageId) {
        updateStorySelection();
        setSelectedStageId(null);
      }
    };
    window.addEventListener("keydown", closePanel);
    return () => window.removeEventListener("keydown", closePanel);
  }, [selectedCaseId, selectedFindingId, selectedStageId, sourceReference]);

  const visibleEvidence = useMemo(() => {
    const activeFinding = story?.findings.find((finding) => finding.findingId === selectedFindingId);
    if (!activeFinding) return [];
    const matchingCaseReferences = selectedCaseId
      ? activeFinding.evidenceRefs.filter((reference) => reference.case_id === selectedCaseId)
      : [];
    return matchingCaseReferences.length > 0 ? matchingCaseReferences : activeFinding.evidenceRefs;
  }, [selectedCaseId, selectedFindingId, story]);

  if (state === "loading") {
    return (
      <section className="process-story" aria-busy="true" aria-label="Building your process story">
        <p className="eyebrow">{tr("Current process", "Aktueller Prozess")}</p>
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
  const orderedStages = [...story.stages].sort((left, right) => left.position - right.position);
  const stagesById = new Map(orderedStages.map((stage) => [stage.stageId, stage]));
  const primaryStages = story.primaryPathStageIds
    .map((stageId) => stagesById.get(stageId))
    .filter((stage): stage is ProcessStoryViewModel["stages"][number] => Boolean(stage));
  const branchStages = story.branchStageIds
    .map((stageId) => stagesById.get(stageId))
    .filter((stage): stage is ProcessStoryViewModel["stages"][number] => Boolean(stage));
  const hasPrimaryPath = primaryStages.length > 0;
  const selectedStage = stagesById.get(selectedStageId ?? "") ?? null;
  const selectedFinding = story.findings.find((finding) => finding.findingId === selectedFindingId) ?? null;
  const relatedFindings = selectedStage
    ? story.findings.filter((finding) => finding.stageIds.includes(selectedStage.stageId))
    : story.findings;

  function selectStage(stageId: string) {
    updateStorySelection("stage", stageId);
    setSelectedStageId(stageId);
    setSelectedFindingId(null);
    setSelectedCaseId(null);
    setSourceReference(null);
  }

  function selectFinding(findingId: string) {
    const finding = story!.findings.find((item) => item.findingId === findingId);
    updateStorySelection("finding", findingId);
    setSelectedFindingId(findingId);
    setSelectedStageId(finding?.stageIds[0] ?? null);
    setSelectedCaseId(null);
    setSourceReference(null);
  }

  function selectCase(caseId: string) {
    updateStorySelection("case", caseId);
    setSelectedCaseId(caseId);
    setSourceReference(null);
  }

  function selectSource(reference: EvidenceRef) {
    updateStorySelection("source", sourceReferenceKey(reference));
    setSourceReference(reference);
  }

  function closeSelection(kind: StorySelectionKind) {
    if (kind === "source" && selectedCaseId) updateStorySelection("case", selectedCaseId);
    else if ((kind === "source" || kind === "case") && selectedFindingId) updateStorySelection("finding", selectedFindingId);
    else if (selectedStageId) updateStorySelection("stage", selectedStageId);
    else updateStorySelection();

    if (kind === "source") setSourceReference(null);
    else if (kind === "case") setSelectedCaseId(null);
    else if (kind === "finding") setSelectedFindingId(null);
    else setSelectedStageId(null);
  }

  async function askAboutSelection() {
    const trimmedQuestion = question.trim();
    if (!story || !trimmedQuestion || isRunning) return;
    setRuntimeError("");
    setRuntimeEvents([]);
    setConversation((messages) => [...messages, { role: "user", text: trimmedQuestion }]);
    setQuestion("");
    try {
      const submitted = await submitRuntimeQuery(
        story.generatedLogId,
        trimmedQuestion,
        conversationId,
        {},
        {
          journeyId: story.journeyId,
          activeStageId: selectedStageId,
          activeFindingId: selectedFindingId,
          activeCaseId: selectedCaseId,
        },
      );
      setConversationId(submitted.conversation_id ?? conversationId);
      setRuntimeRunId(submitted.run_id);
    } catch (error) {
      setRuntimeError(error instanceof Error ? error.message : "Traceory could not start this question.");
    }
  }

  const run = polledRun.run?.run_id === runtimeRunId ? polledRun.run : null;
  const isRunning = Boolean(runtimeRunId && (!run || (run.lifecycle_status !== "completed" && run.lifecycle_status !== "failed")));
  const phases: AskPhase[] = ["Plan", "Evidence", "Answer"];
  const suggestedQuestions = selectedFinding
    ? [tr("Why are these cases affected?", "Warum sind diese Fälle betroffen?"), tr("What should I check first?", "Was sollte ich zuerst prüfen?")]
    : selectedStage
      ? [tr("What happens at this step?", "Was passiert in diesem Schritt?"), tr("What should I check here?", "Was sollte ich hier prüfen?")]
      : [tr("Where does work wait longest?", "Wo wartet die Arbeit am längsten?"), tr("What repeats most?", "Was wiederholt sich am häufigsten?")];
  const askPanel = (
    <section className="process-story-ask" aria-labelledby="process-story-ask-title">
      <div>
        <p className="eyebrow">{tr("Ask Traceory", "Traceory fragen")}</p>
        <h2 id="process-story-ask-title">{selectedFinding ? tr("Ask about this finding", "Fragen zu diesem Befund") : tr("Ask about this process", "Fragen zu diesem Prozess stellen")}</h2>
        <p>{tr("Traceory uses the current process selection and its source-backed evidence.", "Traceory verwendet die aktuelle Prozessauswahl und die zugehörigen Quelldaten.")}</p>
      </div>
      <div className="process-story-suggested-questions" aria-label={tr("Suggested questions", "Vorgeschlagene Fragen")}>
        {suggestedQuestions.map((suggestion) => <button className="ghost" key={suggestion} onClick={() => setQuestion(suggestion)} type="button">{suggestion}</button>)}
      </div>
      {conversation.length > 0 && (
        <div className="process-story-conversation" aria-live="polite">
          {conversation.map((message, index) => (
            <article className={`process-story-message-bubble ${message.role}`} key={`${message.role}-${message.runId ?? index}`}>
              <strong>{message.role === "user" ? tr("You", "Sie") : "Traceory"}</strong>
              <p>{message.text}</p>
            </article>
          ))}
        </div>
      )}
      {runtimeRunId && (
        <div className="process-story-run-progress" aria-live="polite" aria-label="Analysis progress">
          {phases.map((phase) => {
            const status = phaseStatus(phase, runtimeEvents, run?.lifecycle_status);
            return <span aria-label={`${phase}: ${status}`} className={status} key={phase} title={`${phase}: ${status}`}>{phase}</span>;
          })}
        </div>
      )}
      {runtimeError && <StoryError message={runtimeError} />}
      {polledRun.error && <StoryError message={polledRun.error} />}
      <div className="process-story-ask-form">
        <label className="sr-only" htmlFor="process-story-question">{tr("Question about this process", "Frage zu diesem Prozess")}</label>
        <textarea
          id="process-story-question"
          onChange={(event) => setQuestion(event.target.value)}
          placeholder={tr("Ask what is slowing this process down, what repeats, or what to improve first.", "Fragen Sie, was den Prozess verlangsamt, was sich wiederholt oder was zuerst verbessert werden sollte.")}
          value={question}
        />
        <button disabled={!question.trim() || isRunning} onClick={() => void askAboutSelection()} type="button">
          {isRunning ? tr("Analyzing…", "Analyse läuft…") : tr("Ask Traceory", "Traceory fragen")}
        </button>
      </div>
    </section>
  );

  return (
    <section className="process-story" aria-label={`${story.title} process story`}>
      <header className="process-story-header">
        <div>
          <p className="eyebrow">{tr("Current process", "Aktueller Prozess")}</p>
          <h1>{story.title}</h1>
          <p>{story.summary}</p>
        </div>
        <div className="process-story-header-actions">
          <p className="process-story-scope">{story.scope.caseCount.toLocaleString(localeTag())} {tr("cases in scope", "Fälle im Umfang")}</p>
        </div>
      </header>

      {hasPrimaryPath ? (
        <>
          <ol className="process-story-path" aria-label={tr("Main process path", "Hauptprozesspfad")}>
            {primaryStages.map((stage, index) => {
              const nextStage = primaryStages[index + 1];
              return (
                <li className="process-story-stage" key={`${stage.stageId}-${index}`}>
                  <button
                    aria-pressed={selectedStage?.stageId === stage.stageId}
                    className={`process-story-stage-card${selectedStage?.stageId === stage.stageId ? " selected" : ""}`}
                    onClick={() => selectStage(stage.stageId)}
                    type="button"
                  >
                    <span className="process-story-stage-position">{stagePositionLabel(stage, index, primaryStages.length)}</span>
                    <strong>{stage.label}</strong>
                    <span>{stage.caseCount.toLocaleString(localeTag())} {tr("cases reached this step", "Fälle erreichten diesen Schritt")}</span>
                  </button>
                  {nextStage && (
                    <span className="process-story-transition" aria-hidden="true">
                      <b>→</b>
                    </span>
                  )}
                </li>
              );
            })}
          </ol>
          <p className="sr-only">{primaryStages.map((stage) => stage.label).join(", then ")}.</p>
        </>
      ) : (
        <section className="process-story-no-route" aria-labelledby="process-story-no-route-title">
          <div>
            <p className="eyebrow">{tr("Main route unavailable", "Hauptroute nicht verfügbar")}</p>
            <h2 id="process-story-no-route-title">{tr("One representative route could not be confirmed", "Eine repräsentative Route konnte nicht bestätigt werden")}</h2>
          </div>
          <p>{tr("Review the observed steps below. The complete process map remains available from the page navigation.", "Prüfen Sie die beobachteten Schritte unten. Die vollständige Prozesskarte bleibt über die Seitennavigation erreichbar.")}</p>
        </section>
      )}

      {priorityFinding && !selectedFinding && (
        <section className="process-story-finding" aria-labelledby="process-story-finding-title">
          <div>
            <p className="eyebrow">{tr("What Traceory found", "Was Traceory gefunden hat")}</p>
            <h2 id="process-story-finding-title">{tr("Check first", "Zuerst prüfen")}: {priorityFinding.title}</h2>
            <p>{priorityFinding.observedFact}</p>
          </div>
          <button onClick={() => selectFinding(priorityFinding.findingId)} type="button">
            {tr("Review", "Prüfen")} {priorityFinding.affectedCaseCount.toLocaleString(localeTag())} {tr("affected items", "betroffene Einträge")}
          </button>
        </section>
      )}

      {branchStages.length > 0 && (
        <details className="process-story-branches">
          <summary>
            <span>
              <span className="eyebrow">{hasPrimaryPath ? tr("Other observed paths", "Weitere beobachtete Pfade") : tr("Observed process evidence", "Beobachtete Prozessnachweise")}</span>
              <strong>{hasPrimaryPath ? tr("Steps used by other cases", "Schritte in anderen Fällen") : tr("Steps found in the selected work", "Schritte in den ausgewählten Arbeitsdaten")}</strong>
            </span>
            <span>{branchStages.length}</span>
          </summary>
          <div className="process-story-branch-list">
            {branchStages.map((stage) => (
              <button
                aria-pressed={selectedStage?.stageId === stage.stageId}
                className={`process-story-stage-card${selectedStage?.stageId === stage.stageId ? " selected" : ""}`}
                key={stage.stageId}
                onClick={() => selectStage(stage.stageId)}
                type="button"
              >
                <strong>{stage.label}</strong>
                <span>{stage.caseCount.toLocaleString(localeTag())} {tr("cases reached this step", "Fälle erreichten diesen Schritt")}</span>
              </button>
            ))}
          </div>
        </details>
      )}

      {selectedStage && !selectedFinding && (
        <section className="process-story-panel" aria-labelledby="selected-stage-title">
          <div className="process-story-panel-header">
            <div>
              <p className="eyebrow">{tr("Selected stage", "Ausgewählter Schritt")}</p>
              <h2 id="selected-stage-title">{selectedStage.label}</h2>
            </div>
            <button className="ghost" onClick={() => closeSelection("stage")} type="button">{tr("Close", "Schließen")}</button>
          </div>
          <p>{selectedStage.caseCount.toLocaleString(localeTag())} {tr("cases reached this stage.", "Fälle erreichten diesen Schritt.")}</p>
          {relatedFindings.length > 0 ? (
            <div className="process-story-list" aria-label="Related findings">
              {relatedFindings.map((finding) => (
                <button className="process-story-list-item" key={finding.findingId} onClick={() => selectFinding(finding.findingId)} type="button">
                  <strong>{finding.title}</strong>
                  <span>{finding.affectedCaseCount.toLocaleString(localeTag())} {tr("affected cases", "betroffene Fälle")}</span>
                </button>
              ))}
            </div>
          ) : <p>{tr("No evidence-backed finding is linked to this stage yet.", "Mit diesem Schritt ist noch kein belegter Befund verknüpft.")}</p>}
        </section>
      )}

      {selectedFinding && (
        <section className="process-story-panel" aria-labelledby="selected-finding-title">
          <div className="process-story-panel-header">
            <div>
              <p className="eyebrow">{tr("Finding evidence", "Nachweise zum Befund")}</p>
              <h2 id="selected-finding-title">{selectedFinding.title}</h2>
            </div>
            <button className="ghost" onClick={() => closeSelection("finding")} type="button">{tr("Close", "Schließen")}</button>
          </div>
          <p>{selectedFinding.observedFact}</p>
          {selectedFinding.limitations.length > 0 && <p className="process-story-panel-note">{selectedFinding.limitations.join(" ")}</p>}

          <h3>{tr("Affected cases", "Betroffene Fälle")}</h3>
          <div className="process-story-list" aria-label="Affected cases">
            {selectedFinding.affectedCaseIds.map((caseId) => (
              <button
                aria-pressed={selectedCaseId === caseId}
                className="process-story-list-item"
                key={caseId}
                onClick={() => selectCase(caseId)}
                type="button"
              >
                <strong>{caseId}</strong>
                <span>{tr("View timeline and source records", "Zeitverlauf und Quelldatensätze anzeigen")}</span>
              </button>
            ))}
          </div>

          {selectedCaseId && (
            <section className="process-story-case" aria-live="polite" aria-labelledby="selected-case-title">
              <h3 id="selected-case-title">{selectedCaseId}</h3>
              {caseError && <StoryError message={caseError} />}
              {!caseError && !caseDetail && <p>{tr("Loading the case timeline…", "Fallverlauf wird geladen…")}</p>}
              {caseDetail && (
                <>
                  <p>{caseDetail.event_count.toLocaleString(localeTag())} {tr("events in this case.", "Ereignisse in diesem Fall.")}</p>
                  <ol className="process-story-event-list">
                    {caseDetail.events.map((event, index) => <li key={`${event.activity}-${event.timestamp ?? ""}-${index}`}>{event.activity}{event.timestamp ? ` · ${event.timestamp}` : ""}</li>)}
                  </ol>
                </>
              )}
              <h3>{tr("Source records", "Quelldatensätze")}</h3>
              {visibleEvidence.length > 0 ? (
                <div className="process-story-list">
                  {visibleEvidence.map((reference) => {
                    const available = reference.source_type === "event_log" && reference.source_log_id && reference.source_row_number;
                    return (
                      <button
                        className="process-story-list-item"
                        disabled={!available}
                        key={sourceReferenceKey(reference)}
                        onClick={() => selectSource(reference)}
                        type="button"
                      >
                        <strong>{reference.label}</strong>
                        <span>{available ? `${reference.source_filename ?? tr("Source file", "Quelldatei")}, ${tr("row", "Zeile")} ${reference.source_row_number}` : tr("Source-row reference unavailable", "Quellzeilenverweis nicht verfügbar")}</span>
                      </button>
                    );
                  })}
                </div>
              ) : <p>{tr("No source-row reference is available for this case.", "Für diesen Fall ist kein Quellzeilenverweis verfügbar.")}</p>}
            </section>
          )}

          {sourceReference && (
            <section className="process-story-source" aria-live="polite" aria-labelledby="source-row-title">
              <div className="process-story-panel-header">
                <h3 id="source-row-title">{tr("Source row", "Quellzeile")}</h3>
                <button className="ghost" onClick={() => closeSelection("source")} type="button">{tr("Back", "Zurück")}</button>
              </div>
              {sourceError && <StoryError message={sourceError} />}
              {!sourceError && !sourceRow && <p>{tr("Loading source row…", "Quellzeile wird geladen…")}</p>}
              {sourceRow && (
                <>
                  <p>{sourceRow.filename}, row {sourceRow.source_row_number}</p>
                  <dl className="process-story-source-values">
                    {Object.entries(sourceRow.values).map(([column, value]) => <div key={column}><dt>{column}</dt><dd>{String(value ?? "")}</dd></div>)}
                  </dl>
                </>
              )}
            </section>
          )}
        </section>
      )}

      {selectedFinding && askPanel}

      {story.limitations.length > 0 && (
        <details className="process-story-limitations">
          <summary>{state === "degraded" ? tr("Some results need extra care", "Einige Ergebnisse erfordern besondere Aufmerksamkeit") : tr("About these results", "Über diese Ergebnisse")}</summary>
          <div>
            <p>{tr("Open these notes to see what the available data could not confirm.", "Diese Hinweise zeigen, was mit den verfügbaren Daten nicht bestätigt werden konnte.")}</p>
            <ul>{story.limitations.map((limitation) => <li key={limitation.code}>{limitation.message}</li>)}</ul>
          </div>
        </details>
      )}

      {!selectedFinding && askPanel}
    </section>
  );
}
