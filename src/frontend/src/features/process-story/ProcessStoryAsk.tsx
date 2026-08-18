import { LoaderCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { runAssistantText, snapshotRunOutcome } from "../../adapters/runAdapter";
import { formatSeconds } from "../../adapters/profileAdapter";
import { ApiError } from "../../api/client";
import { submitRuntimeQuery } from "../../api/runtime";
import { cancelRun, getRun, getRunEvents } from "../../api/runs";
import { useRunPolling } from "../../hooks/useRunPolling";
import { localeTag, tr } from "../../locale";
import { readRunIdFromUrl, replaceCurrentRunUrl } from "../../navigation/runUrl";
import type { RunEvent, RunResultResponse } from "../../types/api";
import { useApprovalResource } from "../approval/useApprovalResource";
import { useToolProposalResource } from "../tool-proposal/useToolProposalResource";
import type { ProcessStoryViewModel } from "./adapter";
import { findingDestinationHref } from "./processStoryNavigation";
import { phaseStatus, type AskPhase, type AskPhaseStatus } from "./runPhase";
import { StoryConversation, type ConversationEvidenceSummary, type ConversationMessage } from "./StoryConversation";
import { StoryError } from "./StoryStates";

export function ProcessStoryAsk({
  story,
  selectedStageId,
  selectedFindingId,
  selectedCaseId,
}: {
  story: ProcessStoryViewModel;
  selectedStageId: string | null;
  selectedFindingId: string | null;
  selectedCaseId: string | null;
}) {
  const [question, setQuestion] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [useWebSources, setUseWebSources] = useState(false);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [conversation, setConversation] = useState<ConversationMessage[]>([]);
  const [runtimeRunId, setRuntimeRunId] = useState<string | null>(null);
  const [runRestoreStatus, setRunRestoreStatus] = useState<"idle" | "loading" | "restored">("idle");
  const [selectedApprovalId, setSelectedApprovalId] = useState<string | null>(null);
  const [selectedToolProposalId, setSelectedToolProposalId] = useState<string | null>(null);
  const [runtimeEvents, setRuntimeEvents] = useState<RunEvent[]>([]);
  const [runtimeError, setRuntimeError] = useState("");
  const [isCancelling, setIsCancelling] = useState(false);
  const restoredRunKeyRef = useRef<string | null>(null);
  const runRestoreRequestRef = useRef<{ key: string; promise: Promise<RunResultResponse> } | null>(null);
  const requestedUrlRunId = readRunIdFromUrl();
  const polledRun = useRunPolling(runtimeRunId);
  const approvalResource = useApprovalResource(selectedApprovalId);
  const toolProposalResource = useToolProposalResource(selectedToolProposalId);
  const selectedFinding = story.findings.find((finding) => finding.findingId === selectedFindingId) ?? null;

  function evidenceSummaryForFinding(findingId: string | null): ConversationEvidenceSummary | null {
    const finding = story.findings.find((item) => item.findingId === findingId);
    if (!finding) return null;
    return {
      affectedCountLabel: `${finding.affectedCaseCount.toLocaleString(localeTag())} ${tr("affected items", "betroffene Vorgänge")}`,
      affectedItemsHref: findingDestinationHref(story, "cases", finding),
      affectedLabel: tr("Affected items", "Betroffene Vorgänge"),
      affectedSeconds: finding.comparison?.flaggedMedianWaitingSeconds ?? null,
      affectedValue: formatSeconds(finding.comparison?.flaggedMedianWaitingSeconds ?? null),
      correctionHref: "#process-story-explanation",
      evidenceHref: "#finding-evidence",
      typicalLabel: tr("Typical items", "Typische Vorgänge"),
      typicalSeconds: finding.comparison?.typicalMedianWaitingSeconds ?? null,
      typicalValue: formatSeconds(finding.comparison?.typicalMedianWaitingSeconds ?? null),
    };
  }

  const answerEvidenceSummary = evidenceSummaryForFinding(selectedFindingId);

  useEffect(() => {
    if (!requestedUrlRunId) {
      setRunRestoreStatus("idle");
      return;
    }
    const expectedLogId = story.generatedLogId;
    const key = `${expectedLogId}:${requestedUrlRunId}`;
    if (restoredRunKeyRef.current === key) return;
    if (runRestoreRequestRef.current?.key !== key) {
      runRestoreRequestRef.current = { key, promise: getRun(requestedUrlRunId) };
    }
    let current = true;
    setRunRestoreStatus("loading");
    setRuntimeError("");
    setRuntimeRunId(null);
    setRuntimeEvents([]);
    setConversation([]);
    setConversationId(null);
    setSelectedApprovalId(null);
    approvalResource.reset();
    setSelectedToolProposalId(null);
    toolProposalResource.reset();
    runRestoreRequestRef.current.promise
      .then((run) => {
        if (!current) return;
        if (run.log_id !== expectedLogId) {
          restoredRunKeyRef.current = key;
          replaceCurrentRunUrl({ runId: null });
          setRunRestoreStatus("idle");
          setRuntimeError(tr(
            "This saved analysis belongs to a different work file.",
            "Diese gespeicherte Analyse gehört zu einem anderen Prozessprotokoll.",
          ));
          return;
        }
        const terminal = ["completed", "failed", "cancelled"].includes(run.lifecycle_status);
        const assistantText = runAssistantText(run, tr(
          "Traceory could not generate an interpretation. The verified Story is still available above.",
          "Traceory konnte keine Interpretation erstellen. Die überprüfte Story ist oben weiterhin verfügbar.",
        ));
        restoredRunKeyRef.current = key;
        setRuntimeRunId(run.run_id);
        const runFindingId = typeof run.options.active_finding_id === "string" ? run.options.active_finding_id : null;
        setConversation((messages) => {
          const withQuestion = messages.some((message) => message.role === "user" && message.runId === run.run_id)
            ? messages
            : [...messages, { role: "user" as const, text: run.question, runId: run.run_id }];
          return !terminal || withQuestion.some((message) => message.role === "assistant" && message.runId === run.run_id)
            ? withQuestion
            : [...withQuestion, {
                role: "assistant",
                text: assistantText,
                runId: run.run_id,
                runOutcome: snapshotRunOutcome(run),
                evidenceSummary: evidenceSummaryForFinding(runFindingId),
                ...(run.approval_id ? { approvalId: run.approval_id } : {}),
                ...(run.tool_proposal_id ? { toolProposalId: run.tool_proposal_id } : {}),
              }];
        });
        setSelectedApprovalId(run.approval_id ?? null);
        setSelectedToolProposalId(run.tool_proposal_id ?? null);
        setRunRestoreStatus("restored");
      })
      .catch((loadError: unknown) => {
        if (!current) return;
        setRunRestoreStatus("idle");
        if (loadError instanceof ApiError && loadError.status === 404) {
          restoredRunKeyRef.current = key;
          replaceCurrentRunUrl({ runId: null });
          setRuntimeError(tr(
            "The saved analysis could not be found. The Process Story is still available.",
            "Die gespeicherte Analyse wurde nicht gefunden. Die Process Story ist weiterhin verfügbar.",
          ));
        } else {
          runRestoreRequestRef.current = null;
          setRuntimeError(tr(
            "The saved analysis could not be loaded. The Process Story is still available.",
            "Die gespeicherte Analyse konnte nicht geladen werden. Die Process Story ist weiterhin verfügbar.",
          ));
        }
      });
    return () => { current = false; };
  }, [requestedUrlRunId, story.generatedLogId]);

  useEffect(() => {
    if (!runtimeRunId) {
      setRuntimeEvents([]);
      return;
    }
    let current = true;
    getRunEvents(runtimeRunId)
      .then((response) => { if (current) setRuntimeEvents(response.events); })
      .catch((loadError: unknown) => {
        if (current) setRuntimeError(loadError instanceof Error ? loadError.message : "Run events could not be loaded.");
      });
    return () => { current = false; };
  }, [polledRun.run, runtimeRunId]);

  useEffect(() => {
    const run = polledRun.run;
    if (!run || run.run_id !== runtimeRunId || !["completed", "failed", "cancelled"].includes(run.lifecycle_status)) return;
    const text = runAssistantText(run, tr(
      "Traceory could not generate an interpretation. The verified Story is still available above.",
      "Traceory konnte keine Interpretation erstellen. Die überprüfte Story ist oben weiterhin verfügbar.",
    ));
    setSelectedApprovalId(run.approval_id ?? null);
    setSelectedToolProposalId(run.tool_proposal_id ?? null);
    setConversation((messages) => messages.some((message) => message.role === "assistant" && message.runId === run.run_id)
      ? messages
      : [...messages, {
          role: "assistant",
          text,
          runId: run.run_id,
          runOutcome: snapshotRunOutcome(run),
          evidenceSummary: [...messages].reverse().find((message) => message.role === "user")?.evidenceSummary ?? null,
          ...(run.approval_id ? { approvalId: run.approval_id } : {}),
          ...(run.tool_proposal_id ? { toolProposalId: run.tool_proposal_id } : {}),
        }]);
  }, [polledRun.run, runtimeRunId]);

  useEffect(() => {
    const completedRun = polledRun.run;
    if (completedRun?.run_id !== runtimeRunId || completedRun.runtime_status !== "needs_clarification") return;
    window.requestAnimationFrame(() => {
      const input = document.getElementById("process-story-question") as HTMLTextAreaElement | null;
      input?.scrollIntoView({ behavior: "smooth", block: "center" });
      input?.focus();
    });
  }, [polledRun.run?.runtime_status, polledRun.run?.run_id, runtimeRunId]);

  async function ask() {
    const trimmedQuestion = question.trim();
    if (!trimmedQuestion || isRunning || isSubmitting || runRestoreStatus === "loading") return;
    setIsSubmitting(true);
    replaceCurrentRunUrl({ runId: null });
    restoredRunKeyRef.current = null;
    runRestoreRequestRef.current = null;
    setRunRestoreStatus("idle");
    setRuntimeRunId(null);
    setSelectedApprovalId(null);
    approvalResource.reset();
    setSelectedToolProposalId(null);
    toolProposalResource.reset();
    setRuntimeError("");
    setRuntimeEvents([]);
    setConversation((messages) => [...messages, { role: "user", text: trimmedQuestion, evidenceSummary: answerEvidenceSummary }]);
    setQuestion("");
    try {
      const submitted = await submitRuntimeQuery(
        story.generatedLogId,
        trimmedQuestion,
        conversationId,
        {},
        {
          journeyId: story.journeyId,
          storyRevision: story.storyRevision,
          storyProjection: story.storyProjection,
          activeStageId: selectedStageId,
          activeFindingId: selectedFindingId,
          activeCaseId: selectedCaseId,
          webEvidenceMode: useWebSources ? "required" : "auto",
        },
      );
      setConversationId(submitted.conversation_id ?? conversationId);
      setRuntimeRunId(submitted.run_id);
      restoredRunKeyRef.current = `${story.generatedLogId}:${submitted.run_id}`;
      replaceCurrentRunUrl({ runId: submitted.run_id, logId: story.generatedLogId });
      setUseWebSources(false);
    } catch (submitError) {
      setConversation((messages) => {
        const last = messages.at(-1);
        return last?.role === "user" && last.text === trimmedQuestion ? messages.slice(0, -1) : messages;
      });
      setQuestion(trimmedQuestion);
      setRuntimeError(submitError instanceof Error ? submitError.message : "Traceory could not start this question.");
    } finally {
      setIsSubmitting(false);
    }
  }

  async function stop() {
    if (!runtimeRunId || isCancelling) return;
    setIsCancelling(true);
    setRuntimeError("");
    const lastQuestion = [...conversation].reverse().find((message) => message.role === "user")?.text ?? "";
    try {
      await cancelRun(runtimeRunId);
      if (lastQuestion) setQuestion(lastQuestion);
    } catch (cancelError) {
      setRuntimeError(cancelError instanceof Error ? cancelError.message : "Traceory could not stop this analysis.");
    } finally {
      setIsCancelling(false);
    }
  }

  const run = polledRun.run?.run_id === runtimeRunId ? polledRun.run : null;
  const isRunning = Boolean(runtimeRunId && (!run || !["completed", "failed", "cancelled"].includes(run.lifecycle_status)));
  const suggestedQuestions = selectedFinding
    ? [tr("Why are these affected?", "Warum sind diese Vorgänge betroffen?"), tr("What should I check first?", "Was sollte ich zuerst prüfen?"), tr("Search the web for examples and sources.", "Im Web nach Beispielen und Quellen suchen.")]
    : selectedStageId
      ? [tr("What happens at this step?", "Was passiert in diesem Schritt?"), tr("What should I check here?", "Was sollte ich hier prüfen?")]
      : [tr("Which problem matters most?", "Welches Problem ist am wichtigsten?"), tr("What should I do first?", "Was sollte ich zuerst tun?"), tr("Search the web for examples and sources.", "Im Web nach Beispielen und Quellen suchen.")];
  const phases: AskPhase[] = ["Plan", "Evidence", "Answer"];
  const phaseLabels: Record<AskPhase, string> = {
    Plan: tr("Understand question", "Frage verstehen"),
    Evidence: tr("Check evidence", "Nachweise prüfen"),
    Answer: tr("Write answer", "Antwort schreiben"),
  };
  const phaseStatusLabels: Record<AskPhaseStatus, string> = {
    waiting: tr("waiting", "wartet"),
    active: tr("active", "aktiv"),
    complete: tr("complete", "abgeschlossen"),
    degraded: tr("degraded", "eingeschränkt"),
    failed: tr("failed", "fehlgeschlagen"),
  };

  return (
    <section className="process-story-ask" id="process-story-ask" aria-labelledby="process-story-ask-title">
      <div>
        <p className="eyebrow">{tr("Ask Traceory", "Traceory fragen")} <span className="process-story-shortcut-hint">{tr("Press", "Taste")} <kbd className="process-story-shortcut" title={tr("Keyboard shortcut", "Tastenkürzel")}>/</kbd> {tr("to focus", "zum Öffnen")}</span></p>
        <h2 id="process-story-ask-title">{selectedFinding ? tr("Ask about this issue", "Zu diesem Problem fragen") : tr("Ask about your work", "Zu Ihren Abläufen fragen")}</h2>
      </div>
      {runRestoreStatus === "loading" && (
        <p aria-label={tr("Loading saved analysis", "Gespeicherte Analyse wird geladen")} className="run-restore-loading" role="status">
          <LoaderCircle className="spin" size={16} />
          {tr("Loading saved analysis…", "Gespeicherte Analyse wird geladen…")}
        </p>
      )}
      {runRestoreStatus === "restored" && (
        <p className="recovered-run-notice" role="status">
          <strong>{tr("Recovered saved analysis", "Gespeicherte Analyse wiederhergestellt")}</strong>
          <span>{tr(
            "Recovered one saved analysis from this link. Earlier chat messages were not restored.",
            "Eine gespeicherte Analyse wurde über diesen Link wiederhergestellt. Frühere Chatnachrichten wurden nicht wiederhergestellt.",
          )}</span>
        </p>
      )}
      <div className="process-story-suggested-questions" aria-label={tr("Suggested questions", "Vorgeschlagene Fragen")}>
        {suggestedQuestions.map((suggestion) => <button className="ghost" key={suggestion} onClick={() => {
          setQuestion(suggestion);
          setUseWebSources(/search the web|im web suchen/i.test(suggestion));
        }} type="button">{suggestion}</button>)}
      </div>
      <StoryConversation
        approvalResource={approvalResource}
        messages={conversation}
        onSelectApproval={setSelectedApprovalId}
        onSelectToolProposal={setSelectedToolProposalId}
        selectedApprovalId={selectedApprovalId}
        selectedToolProposalId={selectedToolProposalId}
        toolProposalResource={toolProposalResource}
      />
      {isRunning && (
        <div className="process-story-run-status" aria-live="polite">
          <div className="process-story-run-progress" aria-label={tr("Analysis progress", "Analysefortschritt")}>
            {phases.map((phase) => {
              const status = phaseStatus(phase, runtimeEvents, run);
              const label = phaseLabels[phase];
              const statusLabel = phaseStatusLabels[status];
              return <span aria-label={`${label}: ${statusLabel}`} className={status} key={phase}><strong>{label}</strong><small>{statusLabel}</small></span>;
            })}
          </div>
          <small>{tr("This may take about a minute. You can keep reviewing the evidence.", "Dies kann etwa eine Minute dauern. Sie können die Nachweise weiter prüfen.")}</small>
          <button className="ghost process-story-cancel-run" disabled={isCancelling || run?.lifecycle_status === "cancelling"} onClick={() => void stop()} type="button">
            {isCancelling || run?.lifecycle_status === "cancelling" ? tr("Stopping…", "Wird beendet…") : tr("Stop analysis", "Analyse beenden")}
          </button>
        </div>
      )}
      {runtimeError && <StoryError message={runtimeError} />}
      {polledRun.error && <StoryError message={polledRun.error} />}
      <form className="process-story-ask-form" onSubmit={(event) => { event.preventDefault(); void ask(); }}>
        <label className="sr-only" htmlFor="process-story-question">{tr("Question about your work", "Frage zu Ihren Abläufen")}</label>
        <textarea
          aria-keyshortcuts="/"
          id="process-story-question"
          onChange={(event) => setQuestion(event.target.value)}
          placeholder={tr("What is going wrong? What should I try first?", "Was läuft schief? Was sollte ich zuerst versuchen?")}
          value={question}
        />
        <label className="process-story-web-option">
          <input checked={useWebSources} disabled={isRunning || isSubmitting} onChange={(event) => setUseWebSources(event.target.checked)} type="checkbox" />
          <span>{tr("Use current web sources", "Aktuelle Webquellen verwenden")}</span>
        </label>
        <button disabled={!question.trim() || isRunning || isSubmitting || runRestoreStatus === "loading"} type="submit">
          {isRunning || isSubmitting ? tr("Analyzing…", "Analyse läuft…") : run?.runtime_status === "needs_clarification" ? tr("Continue analysis", "Analyse fortsetzen") : tr("Ask Traceory", "Traceory fragen")}
        </button>
      </form>
    </section>
  );
}
