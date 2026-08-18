import { useEffect, useLayoutEffect, useRef, useState, type MutableRefObject } from "react";
import { runAssistantText, snapshotRunOutcome, type RunOutcomeSnapshot } from "../adapters/runAdapter";
import { getRunArtifacts } from "../api/artifacts";
import { ApiError, errorMessage } from "../api/client";
import { submitRuntimeQuery } from "../api/runtime";
import { cancelRun, getRun } from "../api/runs";
import { useApprovalResource } from "../features/approval/useApprovalResource";
import { useToolProposalResource } from "../features/tool-proposal/useToolProposalResource";
import { useRunPolling } from "../hooks/useRunPolling";
import { tr } from "../locale";
import { replaceCurrentRunUrl } from "../navigation/runUrl";
import type { CaseFilterContext, LogUploadResponse, RunArtifact, RunResultResponse } from "../types/api";
import type { AgentPhase, ScreenId } from "./workbenchTypes";

export type LoadStatus = "idle" | "loading" | "loaded" | "error";

export type AgentMessage = {
  role: "user" | "assistant";
  text: string;
  runId?: string;
  runOutcome?: RunOutcomeSnapshot;
};

export function useWorkbenchRuntime({
  activeLog,
  activeLogIdRef,
  caseFilterContext,
  setScreen,
}: {
  activeLog: LogUploadResponse | null;
  activeLogIdRef: MutableRefObject<string | null>;
  caseFilterContext: CaseFilterContext;
  setScreen: (screen: ScreenId) => void;
}) {
  const [activeRun, setActiveRun] = useState<RunResultResponse | null>(null);
  const [runtimeStatus, setRuntimeStatus] = useState<LoadStatus>("idle");
  const [runtimeError, setRuntimeError] = useState("");
  const [runRestoreStatus, setRunRestoreStatus] = useState<"idle" | "loading" | "restored">("idle");
  const [pollingRunId, setPollingRunId] = useState<string | null>(null);
  const [artifacts, setArtifacts] = useState<RunArtifact[]>([]);
  const [artifactsStatus, setArtifactsStatus] = useState<LoadStatus>("idle");
  const [artifactsError, setArtifactsError] = useState("");
  const [phase, setPhase] = useState<AgentPhase>("idle");
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [conversation, setConversation] = useState<AgentMessage[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [runId, setRunId] = useState("");
  const activeRunIdRef = useRef<string | null>(null);
  const artifactRequestRef = useRef(0);
  const restoredRunKeyRef = useRef<string | null>(null);
  const runRestoreRequestRef = useRef<{ key: string; promise: Promise<RunResultResponse> } | null>(null);
  const polled = useRunPolling(pollingRunId);
  const approvalResource = useApprovalResource(activeRun?.approval_id ?? null);
  const toolProposalResource = useToolProposalResource(activeRun?.tool_proposal_id ?? null);
  activeRunIdRef.current = activeRun?.run_id ?? null;

  useEffect(() => {
    const run = polled.run;
    if (!run) return;
    setActiveRun(run);
    setPhase(run.lifecycle_status === "completed" ? "completed" : run.lifecycle_status);
    const assistantText = runAssistantText(run, tr(
      "Traceory could not generate an interpretation. The process data is still available.",
      "Traceory konnte keine Interpretation erstellen. Die Prozessdaten sind weiterhin verfügbar.",
    ));
    setAnswer(assistantText);
    if (["completed", "failed", "cancelled"].includes(run.lifecycle_status)) {
      setConversation((messages) => messages.some((message) => message.role === "assistant" && message.runId === run.run_id)
        ? messages
        : [...messages, {
            role: "assistant",
            text: assistantText,
            runId: run.run_id,
            runOutcome: snapshotRunOutcome(run),
          }]);
      setPollingRunId(null);
    }
    setRuntimeStatus("loaded");
    setRuntimeError("");
  }, [polled.run]);

  useLayoutEffect(() => {
    artifactRequestRef.current += 1;
    setArtifacts([]);
    setArtifactsError("");
    setArtifactsStatus(activeRun ? "loading" : "idle");
    if (activeRun) void loadArtifacts(activeRun.run_id);
  }, [activeRun?.run_id]);

  function reset(clearConversation = false) {
    setActiveRun(null);
    setRuntimeStatus("idle");
    setRuntimeError("");
    setRunRestoreStatus("idle");
    setPollingRunId(null);
    setArtifacts([]);
    setArtifactsStatus("idle");
    setArtifactsError("");
    setPhase("idle");
    setQuestion("");
    setAnswer("");
    setRunId("");
    restoredRunKeyRef.current = null;
    runRestoreRequestRef.current = null;
    approvalResource.reset();
    toolProposalResource.reset();
    if (clearConversation) {
      setConversation([]);
      setConversationId(null);
    }
  }

  async function loadExistingRun(nextRunId: string, expectedLogId: string) {
    const key = `${expectedLogId}:${nextRunId}`;
    if (restoredRunKeyRef.current === key) return;
    setRunRestoreStatus("loading");
    setRuntimeStatus("loading");
    setRuntimeError("");
    setActiveRun(null);
    setPollingRunId(null);
    setConversation([]);
    setConversationId(null);
    approvalResource.reset();
    toolProposalResource.reset();
    if (runRestoreRequestRef.current?.key !== key) {
      runRestoreRequestRef.current = { key, promise: getRun(nextRunId) };
    }
    try {
      const run = await runRestoreRequestRef.current.promise;
      if (activeLogIdRef.current !== expectedLogId && activeLog?.log_id !== expectedLogId) return;
      if (run.log_id !== expectedLogId) {
        restoredRunKeyRef.current = key;
        replaceCurrentRunUrl({ runId: null });
        setRunRestoreStatus("idle");
        setRuntimeStatus("error");
        setRuntimeError(tr(
          "This saved analysis belongs to a different work file.",
          "Diese gespeicherte Analyse gehört zu einem anderen Prozessprotokoll.",
        ));
        return;
      }
      const terminal = ["completed", "failed", "cancelled"].includes(run.lifecycle_status);
      const assistantText = runAssistantText(run, tr(
        "Traceory could not generate an interpretation. The process data is still available.",
        "Traceory konnte keine Interpretation erstellen. Die Prozessdaten sind weiterhin verfügbar.",
      ));
      restoredRunKeyRef.current = key;
      setActiveRun(run);
      setRunId(run.run_id);
      setQuestion(run.question);
      setAnswer(assistantText);
      setPhase(run.lifecycle_status);
      setRuntimeStatus("loaded");
      setPollingRunId(terminal ? null : run.run_id);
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
            }];
      });
      setRunRestoreStatus("restored");
    } catch (loadError) {
      setRunRestoreStatus("idle");
      setRuntimeStatus("error");
      if (loadError instanceof ApiError && loadError.status === 404) {
        restoredRunKeyRef.current = key;
        replaceCurrentRunUrl({ runId: null });
        setRuntimeError(tr(
          "The saved analysis could not be found. The process data is still available.",
          "Die gespeicherte Analyse wurde nicht gefunden. Die Prozessdaten sind weiterhin verfügbar.",
        ));
      } else {
        runRestoreRequestRef.current = null;
        setRuntimeError(tr(
          "The saved analysis could not be loaded. The process data is still available.",
          "Die gespeicherte Analyse konnte nicht geladen werden. Die Prozessdaten sind weiterhin verfügbar.",
        ));
      }
    }
  }

  async function submitQuestion(nextQuestion: string) {
    if (!activeLog || runtimeStatus === "loading") return;
    replaceCurrentRunUrl({ runId: null });
    reset();
    setQuestion(nextQuestion);
    setConversation((messages) => [...messages, { role: "user", text: nextQuestion }]);
    setRuntimeStatus("loading");
    setRuntimeError("");
    setScreen("agent");
    setPhase("queued");
    try {
      const submitted = await submitRuntimeQuery(activeLog.log_id, nextQuestion, conversationId, caseFilterContext);
      setActiveRun(submitted);
      setConversationId(submitted.conversation_id ?? conversationId);
      setRunId(submitted.run_id);
      setRuntimeStatus("loaded");
      setPollingRunId(submitted.run_id);
      restoredRunKeyRef.current = `${activeLog.log_id}:${submitted.run_id}`;
      replaceCurrentRunUrl({ runId: submitted.run_id, logId: activeLog.log_id, screen: "agent" });
    } catch (submitError) {
      setRuntimeStatus("error");
      setRuntimeError(readError(submitError));
      setPhase("failed");
    }
  }

  async function stopAgentRun() {
    if (!activeRun || !["queued", "running", "cancelling"].includes(activeRun.lifecycle_status)) return;
    setPhase("cancelling");
    setRuntimeError("");
    try {
      const stopped = await cancelRun(activeRun.run_id);
      setActiveRun(stopped);
      setPhase(stopped.lifecycle_status);
      setPollingRunId(stopped.lifecycle_status === "cancelling" ? stopped.run_id : null);
    } catch (stopError) {
      setRuntimeError(readError(stopError));
    }
  }

  async function loadArtifacts(nextRunId: string) {
    const requestId = ++artifactRequestRef.current;
    setArtifactsStatus("loading");
    setArtifactsError("");
    try {
      const response = await getRunArtifacts(nextRunId);
      if (requestId !== artifactRequestRef.current || activeRunIdRef.current !== nextRunId) return;
      setArtifacts(response.artifacts);
      setArtifactsStatus("loaded");
    } catch (loadError) {
      if (requestId !== artifactRequestRef.current || activeRunIdRef.current !== nextRunId) return;
      setArtifactsStatus("error");
      setArtifactsError(readError(loadError));
    }
  }

  return {
    activeRun,
    runtimeStatus,
    runtimeError,
    runRestoreStatus,
    submitQuestion,
    pollingError: polled.error,
    approval: approvalResource.approval,
    approvalStatus: approvalResource.status,
    approvalError: approvalResource.error ?? "",
    submitApprovalDecision: approvalResource.submitDecision,
    toolProposal: toolProposalResource.proposal,
    toolProposalStatus: toolProposalResource.status,
    toolProposalError: toolProposalResource.error ?? "",
    toolProposalNotice: toolProposalResource.notice ?? "",
    submitToolProposalDecision: toolProposalResource.submitDecision,
    artifacts,
    artifactsStatus,
    artifactsError,
    retryArtifacts: async () => { if (activeRun) await loadArtifacts(activeRun.run_id); },
    phase,
    question,
    answer,
    conversation,
    runId,
    askAgent: (nextQuestion: string) => { void submitQuestion(nextQuestion); },
    stopAgentRun,
    reset,
    loadExistingRun,
  };
}

function readError(error: unknown): string {
  return errorMessage(error, "Request failed. Check that the backend is running.");
}
