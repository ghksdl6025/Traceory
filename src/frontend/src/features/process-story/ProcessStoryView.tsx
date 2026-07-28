import { useEffect, useMemo, useState } from "react";
import { getCaseDetail } from "../../api/cases";
import { getSourceRow } from "../../api/logs";
import { submitRuntimeQuery } from "../../api/runtime";
import { getRunEvents } from "../../api/runs";
import { useRunPolling } from "../../hooks/useRunPolling";
import type { CaseDetailResponse, RunEvent, SourceRowResponse } from "../../types/api";
import type { ProcessStoryViewModel } from "./adapter";

export type ProcessStoryDisplayState = "ready" | "loading" | "empty" | "degraded" | "failed";

type ProcessStoryViewProps = {
  story?: ProcessStoryViewModel;
  state?: ProcessStoryDisplayState;
  errorMessage?: string;
  onRetry?: () => void;
};

function formatDuration(seconds: number | null): string {
  if (seconds === null) return "Timing unavailable";
  if (seconds < 3600) return `${Math.round(seconds / 60)} min typical wait`;
  return `${(seconds / 3600).toFixed(seconds % 3600 === 0 ? 0 : 1)}h typical wait`;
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

type EvidenceRef = ProcessStoryViewModel["findings"][number]["evidenceRefs"][number];

function sourceReferenceKey(reference: EvidenceRef): string {
  return `${reference.source_log_id ?? ""}:${reference.source_row_number ?? ""}`;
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

export function ProcessStoryView({ story, state = "ready", errorMessage, onRetry }: ProcessStoryViewProps) {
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
    setSelectedStageId(null);
    setSelectedFindingId(null);
    setSelectedCaseId(null);
    setCaseDetail(null);
    setCaseError("");
    setSourceReference(null);
    setSourceRow(null);
    setSourceError("");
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
      if (sourceReference) setSourceReference(null);
      else if (selectedCaseId) setSelectedCaseId(null);
      else if (selectedFindingId) setSelectedFindingId(null);
      else if (selectedStageId) setSelectedStageId(null);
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
        <p className="eyebrow">Current process</p>
        <div className="process-story-skeleton title" />
        <p className="process-story-loading-copy">Finding the work sequence and checking timing.</p>
        <div className="process-story-path process-story-skeletons" aria-hidden="true">
          {[1, 2, 3, 4].map((item) => <span className="process-story-skeleton stage" key={item} />)}
        </div>
      </section>
    );
  }

  if (state === "failed") {
    return (
      <StoryMessage
        action={onRetry && <button onClick={onRetry} type="button">Try again</button>}
        title="Traceory could not build this process story"
        tone="danger"
      >
        {errorMessage ?? "Please check the selected files and mappings, then try again."}
      </StoryMessage>
    );
  }

  if (state === "empty" || !story) {
    return <StoryMessage title="A process story is not available yet">These rows do not show a reliable sequence of work. Check the case, activity, and time columns, or choose another file.</StoryMessage>;
  }

  const priorityFinding = story.findings.find((finding) => finding.findingId === story.priorityFindingId) ?? story.findings[0];
  const orderedStages = [...story.stages].sort((left, right) => left.position - right.position);
  const selectedStage = orderedStages.find((stage) => stage.stageId === selectedStageId) ?? null;
  const selectedFinding = story.findings.find((finding) => finding.findingId === selectedFindingId) ?? null;
  const relatedFindings = selectedStage
    ? story.findings.filter((finding) => finding.stageIds.includes(selectedStage.stageId))
    : story.findings;

  function selectStage(stageId: string) {
    setSelectedStageId(stageId);
    setSelectedFindingId(null);
    setSelectedCaseId(null);
    setSourceReference(null);
  }

  function selectFinding(findingId: string) {
    const finding = story!.findings.find((item) => item.findingId === findingId);
    setSelectedFindingId(findingId);
    setSelectedStageId(finding?.stageIds[0] ?? null);
    setSelectedCaseId(null);
    setSourceReference(null);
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

  return (
    <section className="process-story" aria-label={`${story.title} process story`}>
      <header className="process-story-header">
        <div>
          <p className="eyebrow">Current process</p>
          <h1>{story.title}</h1>
          <p>{story.summary}</p>
        </div>
        <p className="process-story-scope">{story.scope.caseCount.toLocaleString()} {story.perspective.caseLabel.toLowerCase()}s in scope</p>
      </header>

      {state === "degraded" && (
        <StoryMessage title="Some process details are unavailable">The work sequence is available, but at least one timing comparison could not be completed.</StoryMessage>
      )}

      <ol className="process-story-path" aria-label="Main process path">
        {orderedStages.map((stage, index) => (
          <li className="process-story-stage" key={stage.stageId}>
            <button
              aria-pressed={selectedStage?.stageId === stage.stageId}
              className={`process-story-stage-card${selectedStage?.stageId === stage.stageId ? " selected" : ""}`}
              onClick={() => selectStage(stage.stageId)}
              type="button"
            >
              <span className="process-story-stage-position">{stage.isStart ? "Start" : stage.isEnd ? "End" : `Step ${index + 1}`}</span>
              <strong>{stage.label}</strong>
              <span>{formatDuration(stage.medianDurationSeconds)}</span>
            </button>
            {index < orderedStages.length - 1 && <span className="process-story-transition" aria-hidden="true">→</span>}
          </li>
        ))}
      </ol>
      <p className="sr-only">{orderedStages.map((stage) => stage.label).join(", then ")}.</p>

      {priorityFinding && !selectedFinding && (
        <section className="process-story-finding" aria-labelledby="process-story-finding-title">
          <p className="eyebrow">What Traceory found</p>
          <h2 id="process-story-finding-title">Check first: {priorityFinding.title}</h2>
          <p>{priorityFinding.observedFact}</p>
          <button onClick={() => selectFinding(priorityFinding.findingId)} type="button">
            Review {priorityFinding.affectedCaseCount.toLocaleString()} {story.perspective.caseLabel.toLowerCase()}s
          </button>
        </section>
      )}

      {selectedStage && !selectedFinding && (
        <section className="process-story-panel" aria-labelledby="selected-stage-title">
          <div className="process-story-panel-header">
            <div>
              <p className="eyebrow">Selected stage</p>
              <h2 id="selected-stage-title">{selectedStage.label}</h2>
            </div>
            <button className="ghost" onClick={() => setSelectedStageId(null)} type="button">Close</button>
          </div>
          <p>{selectedStage.caseCount.toLocaleString()} {story.perspective.caseLabel.toLowerCase()}s reached this stage. {formatDuration(selectedStage.medianDurationSeconds)}.</p>
          {relatedFindings.length > 0 ? (
            <div className="process-story-list" aria-label="Related findings">
              {relatedFindings.map((finding) => (
                <button className="process-story-list-item" key={finding.findingId} onClick={() => selectFinding(finding.findingId)} type="button">
                  <strong>{finding.title}</strong>
                  <span>{finding.affectedCaseCount.toLocaleString()} affected {story.perspective.caseLabel.toLowerCase()}s</span>
                </button>
              ))}
            </div>
          ) : <p>No evidence-backed finding is linked to this stage yet.</p>}
        </section>
      )}

      {selectedFinding && (
        <section className="process-story-panel" aria-labelledby="selected-finding-title">
          <div className="process-story-panel-header">
            <div>
              <p className="eyebrow">Finding evidence</p>
              <h2 id="selected-finding-title">{selectedFinding.title}</h2>
            </div>
            <button className="ghost" onClick={() => setSelectedFindingId(null)} type="button">Close</button>
          </div>
          <p>{selectedFinding.observedFact}</p>
          {selectedFinding.limitations.length > 0 && <p className="process-story-panel-note">{selectedFinding.limitations.join(" ")}</p>}

          <h3>Affected {story.perspective.caseLabel.toLowerCase()}s</h3>
          <div className="process-story-list" aria-label="Affected cases">
            {selectedFinding.affectedCaseIds.map((caseId) => (
              <button
                aria-pressed={selectedCaseId === caseId}
                className="process-story-list-item"
                key={caseId}
                onClick={() => { setSelectedCaseId(caseId); setSourceReference(null); }}
                type="button"
              >
                <strong>{caseId}</strong>
                <span>View timeline and source records</span>
              </button>
            ))}
          </div>

          {selectedCaseId && (
            <section className="process-story-case" aria-live="polite" aria-labelledby="selected-case-title">
              <h3 id="selected-case-title">{selectedCaseId}</h3>
              {caseError && <p className="process-story-panel-error">{caseError}</p>}
              {!caseError && !caseDetail && <p>Loading the case timeline…</p>}
              {caseDetail && (
                <>
                  <p>{caseDetail.event_count.toLocaleString()} events in this {story.perspective.caseLabel.toLowerCase()}.</p>
                  <ol className="process-story-event-list">
                    {caseDetail.events.map((event, index) => <li key={`${event.activity}-${event.timestamp ?? index}`}>{event.activity}{event.timestamp ? ` · ${event.timestamp}` : ""}</li>)}
                  </ol>
                </>
              )}
              <h3>Source records</h3>
              {visibleEvidence.length > 0 ? (
                <div className="process-story-list">
                  {visibleEvidence.map((reference) => {
                    const available = reference.source_type === "event_log" && reference.source_log_id && reference.source_row_number;
                    return (
                      <button
                        className="process-story-list-item"
                        disabled={!available}
                        key={sourceReferenceKey(reference)}
                        onClick={() => setSourceReference(reference)}
                        type="button"
                      >
                        <strong>{reference.label}</strong>
                        <span>{available ? `${reference.source_filename ?? "Source file"}, row ${reference.source_row_number}` : "Source-row reference unavailable"}</span>
                      </button>
                    );
                  })}
                </div>
              ) : <p>No source-row reference is available for this case.</p>}
            </section>
          )}

          {sourceReference && (
            <section className="process-story-source" aria-live="polite" aria-labelledby="source-row-title">
              <div className="process-story-panel-header">
                <h3 id="source-row-title">Source row</h3>
                <button className="ghost" onClick={() => setSourceReference(null)} type="button">Back</button>
              </div>
              {sourceError && <p className="process-story-panel-error">{sourceError}</p>}
              {!sourceError && !sourceRow && <p>Loading source row…</p>}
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

      {story.limitations.length > 0 && (
        <section className="process-story-limitations" aria-labelledby="process-story-limitations-title">
          <h2 id="process-story-limitations-title">What to keep in mind</h2>
          <ul>{story.limitations.map((limitation) => <li key={limitation.code}>{limitation.message}</li>)}</ul>
        </section>
      )}

      <section className="process-story-ask" aria-labelledby="process-story-ask-title">
        <div>
          <p className="eyebrow">Ask Traceory</p>
          <h2 id="process-story-ask-title">Ask about this process</h2>
          <p>Traceory uses the current process selection and its source-backed evidence.</p>
        </div>
        {conversation.length > 0 && (
          <div className="process-story-conversation" aria-live="polite">
            {conversation.map((message, index) => (
              <article className={`process-story-message-bubble ${message.role}`} key={`${message.role}-${message.runId ?? index}`}>
                <strong>{message.role === "user" ? "You" : "Traceory"}</strong>
                <p>{message.text}</p>
              </article>
            ))}
          </div>
        )}
        {runtimeRunId && (
          <div className="process-story-run-progress" aria-live="polite" aria-label="Analysis progress">
            {phases.map((phase) => {
              const status = phaseStatus(phase, runtimeEvents, run?.lifecycle_status);
              return <span className={status} key={phase}>{phase}: {status === "complete" ? "complete" : status === "active" ? "running" : status === "failed" ? "failed" : "waiting for events"}</span>;
            })}
          </div>
        )}
        {runtimeError && <p className="process-story-panel-error">{runtimeError}</p>}
        {polledRun.error && <p className="process-story-panel-error">{polledRun.error}</p>}
        <div className="process-story-ask-form">
          <label className="sr-only" htmlFor="process-story-question">Question about this process</label>
          <textarea
            id="process-story-question"
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="Ask what is slowing this process down, what repeats, or what to improve first."
            value={question}
          />
          <button disabled={!question.trim() || isRunning} onClick={() => void askAboutSelection()} type="button">
            {isRunning ? "Analyzing…" : "Ask Traceory"}
          </button>
        </div>
      </section>
    </section>
  );
}
