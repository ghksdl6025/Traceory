import { createContext, useContext, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { getRunArtifacts } from "../api/artifacts";
import { getCaseDetail, getCases } from "../api/cases";
import { ApiError, errorMessage } from "../api/client";
import {
  convertMilestones,
  deleteLog,
  getLog,
  getLogPreview,
  getLogProfile,
  getProcessMap,
  inferProcessContext,
  listLogs,
  saveColumnMapping,
  saveProcessContext,
  uploadLog,
} from "../api/logs";
import { cancelRun, getRun } from "../api/runs";
import { submitRuntimeQuery } from "../api/runtime";
import { runAssistantText, snapshotRunOutcome, type RunOutcomeSnapshot } from "../adapters/runAdapter";
import { getVariants } from "../api/variants";
import { useRunPolling } from "../hooks/useRunPolling";
import { useApprovalResource } from "../features/approval/useApprovalResource";
import { useToolProposalResource } from "../features/tool-proposal/useToolProposalResource";
import { readRunIdFromUrl, replaceCurrentRunUrl } from "../navigation/runUrl";
import { navigateInApp } from "../navigation/appNavigation";
import { forgetLastOpenedLog, rememberLastOpenedLog } from "../navigation/recentAnalysis";
import { tr } from "../locale";
import type {
  ApprovalResponse,
  ApprovalDecision,
  CaseDetailResponse,
  CaseFilterContext,
  CaseListResponse,
  LogColumnMapping,
  MilestonePreviewRequest,
  LogPreviewResponse,
  LogProfileResponse,
  LogUploadResponse,
  ProcessMapMetric,
  ProcessMapResponse,
  RunArtifact,
  RunResultResponse,
  ToolProposalResponse,
  ToolProposalDecision,
  VariantListResponse,
} from "../types/api";
import { type AgentPhase, type ScreenId } from "./workbenchTypes";

type LoadStatus = "idle" | "loading" | "loaded" | "error";

type WorkbenchContextValue = {
  screen: ScreenId;
  setScreen: (screen: ScreenId) => void;
  imported: boolean;
  activeLog: LogUploadResponse | null;
  uploadStatus: LoadStatus;
  uploadError: string;
  uploadEventLog: (file: File) => Promise<LogUploadResponse | null>;
  recentLogs: LogUploadResponse[];
  recentLogsStatus: LoadStatus;
  recentLogsError: string;
  loadRecentLogs: () => Promise<void>;
  openUploadedLog: (logId: string) => Promise<void>;
  deleteUploadedLog: (logId: string) => Promise<void>;
  preview: LogPreviewResponse | null;
  previewStatus: LoadStatus;
  previewError: string;
  mappingStatus: LoadStatus;
  mappingError: string;
  confirmColumnMapping: (mapping: LogColumnMapping) => Promise<void>;
  confirmMilestoneConversion: (request: MilestonePreviewRequest) => Promise<void>;
  processContextStatus: LoadStatus;
  processContextError: string;
  updateProcessContext: (summary: string) => Promise<void>;
  inferLogProcessContext: () => Promise<void>;
  profile: LogProfileResponse | null;
  profileStatus: LoadStatus;
  profileError: string;
  retryProfile: () => Promise<void>;
  processMap: ProcessMapResponse | null;
  processMapMetric: ProcessMapMetric;
  processMapStatus: LoadStatus;
  processMapError: string;
  setProcessMapMetric: (metric: ProcessMapMetric) => void;
  retryProcessMap: () => Promise<void>;
  cases: CaseListResponse | null;
  casesStatus: LoadStatus;
  casesError: string;
  casesOffset: number;
  selectedCaseFilterKey: string;
  caseFilterContext: CaseFilterContext;
  setCaseFilter: (filterKey: string) => Promise<void>;
  applyCaseFilterContext: (filterContext: CaseFilterContext) => Promise<void>;
  loadCasesPage: (offset: number) => Promise<void>;
  selectedCase: CaseDetailResponse | null;
  selectedCaseStatus: LoadStatus;
  selectedCaseError: string;
  selectCase: (caseId: string) => Promise<void>;
  variants: VariantListResponse | null;
  variantsStatus: LoadStatus;
  variantsError: string;
  retryVariants: () => Promise<void>;
  activeRun: RunResultResponse | null;
  runtimeStatus: LoadStatus;
  runtimeError: string;
  runRestoreStatus: "idle" | "loading" | "restored";
  submitQuestion: (question: string) => Promise<void>;
  pollingError: string;
  approval: ApprovalResponse | null;
  approvalStatus: LoadStatus;
  approvalError: string;
  submitApprovalDecision: (decision: ApprovalDecision) => Promise<void>;
  toolProposal: ToolProposalResponse | null;
  toolProposalStatus: LoadStatus;
  toolProposalError: string;
  toolProposalNotice: string;
  submitToolProposalDecision: (decision: ToolProposalDecision) => Promise<void>;
  artifacts: RunArtifact[];
  artifactsStatus: LoadStatus;
  artifactsError: string;
  retryArtifacts: () => Promise<void>;
  phase: AgentPhase;
  question: string;
  answer: string;
  conversation: AgentMessage[];
  runId: string;
  askAgent: (question: string) => void;
  stopAgentRun: () => Promise<void>;
};

type AgentMessage = {
  role: "user" | "assistant";
  text: string;
  runId?: string;
  runOutcome?: RunOutcomeSnapshot;
};

const WorkbenchContext = createContext<WorkbenchContextValue | null>(null);

export function WorkbenchProvider({ children }: { children: ReactNode }) {
  const [screen, setScreen] = useState<ScreenId>("import");
  const [activeLog, setActiveLog] = useState<LogUploadResponse | null>(null);
  const [uploadStatus, setUploadStatus] = useState<LoadStatus>("idle");
  const [uploadError, setUploadError] = useState("");
  const [recentLogs, setRecentLogs] = useState<LogUploadResponse[]>([]);
  const [recentLogsStatus, setRecentLogsStatus] = useState<LoadStatus>("idle");
  const [recentLogsError, setRecentLogsError] = useState("");
  const [preview, setPreview] = useState<LogPreviewResponse | null>(null);
  const [previewStatus, setPreviewStatus] = useState<LoadStatus>("idle");
  const [previewError, setPreviewError] = useState("");
  const [mappingStatus, setMappingStatus] = useState<LoadStatus>("idle");
  const [mappingError, setMappingError] = useState("");
  const [processContextStatus, setProcessContextStatus] = useState<LoadStatus>("idle");
  const [processContextError, setProcessContextError] = useState("");
  const [profile, setProfile] = useState<LogProfileResponse | null>(null);
  const [profileStatus, setProfileStatus] = useState<LoadStatus>("idle");
  const [profileError, setProfileError] = useState("");
  const [processMap, setProcessMap] = useState<ProcessMapResponse | null>(null);
  const [processMapMetric, setProcessMapMetricState] = useState<ProcessMapMetric>("frequency");
  const [processMapStatus, setProcessMapStatus] = useState<LoadStatus>("idle");
  const [processMapError, setProcessMapError] = useState("");
  const [cases, setCases] = useState<CaseListResponse | null>(null);
  const [casesStatus, setCasesStatus] = useState<LoadStatus>("idle");
  const [casesError, setCasesError] = useState("");
  const [casesOffset, setCasesOffset] = useState(0);
  const [selectedCaseFilterKey, setSelectedCaseFilterKey] = useState("all");
  const [caseFilterContext, setCaseFilterContext] = useState<CaseFilterContext>({ preset: "all" });
  const [selectedCase, setSelectedCase] = useState<CaseDetailResponse | null>(null);
  const [selectedCaseStatus, setSelectedCaseStatus] = useState<LoadStatus>("idle");
  const [selectedCaseError, setSelectedCaseError] = useState("");
  const [variants, setVariants] = useState<VariantListResponse | null>(null);
  const [variantsStatus, setVariantsStatus] = useState<LoadStatus>("idle");
  const [variantsError, setVariantsError] = useState("");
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
  const activeLogIdRef = useRef<string | null>(null);
  const activeRunIdRef = useRef<string | null>(null);
  const artifactRequestRef = useRef(0);
  const restoredRunKeyRef = useRef<string | null>(null);
  const runRestoreRequestRef = useRef<{ key: string; promise: Promise<RunResultResponse> } | null>(null);

  const imported = activeLog !== null;
  const polled = useRunPolling(pollingRunId);
  const approvalResource = useApprovalResource(activeRun?.approval_id ?? null);
  const toolProposalResource = useToolProposalResource(activeRun?.tool_proposal_id ?? null);
  activeRunIdRef.current = activeRun?.run_id ?? null;

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const logId = params.get("log_id");
    if (logId) {
      void loadRecentLogs();
      void loadExistingLog(logId, params);
    } else void loadRecentLogs();
  }, []);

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
      setConversation((messages) =>
        messages.some((message) => message.role === "assistant" && message.runId === run.run_id)
          ? messages
          : [
              ...messages,
              {
                role: "assistant",
                text: assistantText,
                runId: run.run_id,
                runOutcome: snapshotRunOutcome(run),
              },
            ],
      );
    }
    if (["completed", "failed", "cancelled"].includes(run.lifecycle_status)) {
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
    if (!activeRun) return;
    void loadArtifacts(activeRun.run_id);
  }, [activeRun?.run_id]);

  useEffect(() => {
    activeLogIdRef.current = activeLog?.log_id ?? null;
  }, [activeLog?.log_id]);

  function resetRunState(clearConversation = false) {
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

  async function uploadEventLog(file: File) {
    replaceCurrentRunUrl({ runId: null });
    resetRunState(true);
    setUploadStatus("loading");
    setUploadError("");
    setPreview(null);
    setPreviewStatus("idle");
    setPreviewError("");
    setMappingStatus("idle");
    setMappingError("");
    setProfile(null);
    setProcessMap(null);
    setCases(null);
    setCasesOffset(0);
    setCaseFilterContext({ preset: "all" });
    setSelectedCase(null);
    setVariants(null);
    try {
      const log = await uploadLog(file);
      setActiveLog(log);
      rememberLastOpenedLog(log.log_id);
      activeLogIdRef.current = log.log_id;
      setUploadStatus("loaded");
      setScreen("import");
      await Promise.all([loadPreview(log.log_id), loadProfile(log.log_id)]);
      await loadRecentLogs();
      return log;
    } catch (error) {
      setUploadStatus("error");
      setUploadError(readError(error));
      const url = new URL(window.location.href);
      url.searchParams.delete("log_id");
      window.history.replaceState(null, "", url);
      return null;
    }
  }

  async function loadPreview(logId: string) {
    setPreviewStatus("loading");
    setPreviewError("");
    try {
      setPreview(await getLogPreview(logId));
      setPreviewStatus("loaded");
    } catch (error) {
      setPreviewStatus("error");
      setPreviewError(readError(error));
    }
  }

  async function loadRecentLogs() {
    setRecentLogsStatus("loading");
    setRecentLogsError("");
    try {
      setRecentLogs(await listLogs());
      setRecentLogsStatus("loaded");
    } catch (error) {
      setRecentLogsStatus("error");
      setRecentLogsError(readError(error));
    }
  }

  async function openUploadedLog(logId: string) {
    resetRunState(true);
    replaceCurrentRunUrl({ runId: null, logId });
    await loadExistingLog(logId, new URLSearchParams());
  }

  async function deleteUploadedLog(logId: string) {
    await deleteLog(logId);
    setRecentLogs((logs) => logs.filter((log) => log.log_id !== logId));
    if (activeLog?.log_id === logId) {
      forgetLastOpenedLog(logId);
      resetRunState(true);
      setActiveLog(null);
      const url = new URL(window.location.href);
      url.searchParams.delete("log_id");
      url.searchParams.delete("run_id");
      window.history.replaceState(null, "", url);
    }
  }

  async function confirmColumnMapping(mapping: LogColumnMapping) {
    if (!activeLog || mappingStatus === "loading") return;
    setMappingStatus("loading");
    setMappingError("");
    setProcessContextError("");
    try {
      const log = await saveColumnMapping(activeLog.log_id, mapping);
      setActiveLog(log);
      setMappingStatus("loaded");
      navigateInApp(`/?log_id=${encodeURIComponent(log.log_id)}&screen=home`);
    } catch (error) {
      setMappingStatus("error");
      setMappingError(readError(error));
    }
  }

  async function confirmMilestoneConversion(request: MilestonePreviewRequest) {
    if (!activeLog || mappingStatus === "loading") return;
    setMappingStatus("loading");
    setMappingError("");
    setProcessContextError("");
    try {
      const log = await convertMilestones(activeLog.log_id, request);
      setActiveLog(log);
      setMappingStatus("loaded");
      navigateInApp(`/?log_id=${encodeURIComponent(log.log_id)}&screen=home`);
    } catch (error) {
      setMappingStatus("error");
      setMappingError(readError(error));
    }
  }

  async function refreshProcessContext(logId: string) {
      setProcessContextStatus("loading");
      try {
        const log = await inferProcessContext(logId);
        if (activeLogIdRef.current !== logId) return;
        setActiveLog(log);
        setSelectedCaseFilterKey("all");
        setCaseFilterContext({ preset: "all" });
        await Promise.all([
          loadProfile(log.log_id),
          loadCases(log.log_id, 0, { preset: "all" }),
        ]);
        setProcessContextStatus("loaded");
      } catch (error) {
        setProcessContextStatus("error");
        setProcessContextError(readError(error));
      }
  }

  async function updateProcessContext(summary: string) {
    if (!activeLog) return;
    setProcessContextStatus("loading");
    setProcessContextError("");
    try {
      setActiveLog(await saveProcessContext(activeLog.log_id, {
        summary,
        process_name: activeLog.process_context?.process_name,
        case_label: activeLog.process_context?.case_label,
        suggested_kpis: activeLog.process_context?.suggested_kpis ?? [],
        suggested_case_filters: activeLog.process_context?.suggested_case_filters ?? [],
      }));
      setProcessContextStatus("loaded");
    } catch (error) {
      setProcessContextStatus("error");
      setProcessContextError(readError(error));
    }
  }

  async function inferLogProcessContext() {
    if (!activeLog) return;
    setProcessContextStatus("loading");
    setProcessContextError("");
    try {
      const log = await inferProcessContext(activeLog.log_id, true);
      setActiveLog(log);
      setSelectedCaseFilterKey("all");
      setCaseFilterContext({ preset: "all" });
      await Promise.all([
        loadProfile(log.log_id),
        loadCases(log.log_id, 0, { preset: "all" }),
      ]);
      setProcessContextStatus("loaded");
    } catch (error) {
      setProcessContextStatus("error");
      setProcessContextError(readError(error));
    }
  }

  async function loadExistingLog(logId: string, params: URLSearchParams) {
    setUploadStatus("loading");
    setUploadError("");
    let log: LogUploadResponse;
    try {
      const requestedMetric = params.get("metric") === "performance" ? "performance" : "frequency";
      const requestedScreen = readScreen(params.get("screen"));
      log = await getLog(logId);
      setProcessMapMetricState(requestedMetric);
      setCaseFilterContext({ preset: "all" });
      setSelectedCaseFilterKey("all");
      setActiveLog(log);
      rememberLastOpenedLog(log.log_id);
      activeLogIdRef.current = log.log_id;
      setUploadStatus("loaded");
      setScreen(requestedScreen ?? "map");
      await Promise.all([
        loadPreview(log.log_id),
        loadProfile(log.log_id),
        loadProcessMap(log.log_id, requestedMetric, { preset: "all" }),
      ]);
      void Promise.all([
        loadCases(log.log_id, 0, { preset: "all" }),
        loadVariants(log.log_id),
      ]);
      if (!log.process_context?.summary) void refreshProcessContext(log.log_id);
      const caseId = params.get("case_id");
      if (caseId) await loadCaseDetail(log.log_id, caseId);
    } catch (error) {
      setUploadStatus("error");
      setUploadError(readError(error));
      return;
    }
    const requestedRunId = readRunIdFromUrl(params.toString());
    if (requestedRunId) await loadExistingRun(requestedRunId, log.log_id);
  }

  async function retryProfile() {
    if (activeLog) await loadProfile(activeLog.log_id);
  }

  async function retryProcessMap() {
    if (activeLog) await loadProcessMap(activeLog.log_id, processMapMetric, caseFilterContext);
  }

  function setProcessMapMetric(metric: ProcessMapMetric) {
    setProcessMapMetricState(metric);
    if (activeLog) void loadProcessMap(activeLog.log_id, metric, caseFilterContext);
  }

  async function loadProfile(logId: string) {
    setProfileStatus("loading");
    setProfileError("");
    try {
      setProfile(await getLogProfile(logId));
      setProfileStatus("loaded");
    } catch (error) {
      setProfileStatus("error");
      setProfileError(readError(error));
    }
  }

  async function loadProcessMap(logId: string, metric: ProcessMapMetric, filterContext = caseFilterContext) {
    setProcessMapStatus("loading");
    setProcessMapError("");
    try {
      setProcessMap(await getProcessMap(logId, metric, filterContext));
      setProcessMapStatus("loaded");
    } catch (error) {
      setProcessMapStatus("error");
      setProcessMapError(readError(error));
    }
  }

  async function loadCases(logId: string, offset: number, filterContext = caseFilterContext) {
    setCasesStatus("loading");
    setCasesError("");
    try {
      setCases(await getCases(logId, 50, offset, filterContext));
      setCasesOffset(offset);
      setSelectedCaseFilterKey(filterContext.preset ?? "custom");
      setCasesStatus("loaded");
    } catch (error) {
      setCasesStatus("error");
      setCasesError(readError(error));
    }
  }

  async function loadCasesPage(offset: number) {
    if (activeLog) await loadCases(activeLog.log_id, Math.max(0, offset));
  }

  async function setCaseFilter(filterKey: string) {
    await applyCaseFilterContext({ preset: filterKey });
  }

  async function applyCaseFilterContext(filterContext: CaseFilterContext) {
    setSelectedCase(null);
    setCaseFilterContext(filterContext);
    setSelectedCaseFilterKey(filterContext.preset ?? "custom");
    if (activeLog) {
      await Promise.all([
        loadCases(activeLog.log_id, 0, filterContext),
        loadProcessMap(activeLog.log_id, processMapMetric, filterContext),
        loadVariants(activeLog.log_id, filterContext),
      ]);
    }
  }

  async function selectCase(caseId: string) {
    if (!activeLog) return;
    await loadCaseDetail(activeLog.log_id, caseId);
  }

  async function loadCaseDetail(logId: string, caseId: string) {
    setSelectedCaseStatus("loading");
    setSelectedCaseError("");
    try {
      setSelectedCase(await getCaseDetail(logId, caseId));
      setSelectedCaseStatus("loaded");
    } catch (error) {
      setSelectedCaseStatus("error");
      setSelectedCaseError(readError(error));
    }
  }

  async function loadVariants(logId: string, filterContext = caseFilterContext) {
    setVariantsStatus("loading");
    setVariantsError("");
    try {
      setVariants(await getVariants(logId, 20, 0, filterContext));
      setVariantsStatus("loaded");
    } catch (error) {
      setVariantsStatus("error");
      setVariantsError(readError(error));
    }
  }

  async function retryVariants() {
    if (activeLog) await loadVariants(activeLog.log_id);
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
    } catch (error) {
      setRunRestoreStatus("idle");
      setRuntimeStatus("error");
      if (error instanceof ApiError && error.status === 404) {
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
    resetRunState();
    setQuestion(nextQuestion);
    setConversation((messages) => [...messages, { role: "user", text: nextQuestion }]);
    setRuntimeStatus("loading");
    setRuntimeError("");
    setScreen("agent");
    setPhase("queued");
    try {
      const submitted = await submitRuntimeQuery(
        activeLog.log_id,
        nextQuestion,
        conversationId,
        caseFilterContext,
      );
      setActiveRun(submitted);
      setConversationId(submitted.conversation_id ?? conversationId);
      setRunId(submitted.run_id);
      setRuntimeStatus("loaded");
      setPollingRunId(submitted.run_id);
      restoredRunKeyRef.current = `${activeLog.log_id}:${submitted.run_id}`;
      replaceCurrentRunUrl({
        runId: submitted.run_id,
        logId: activeLog.log_id,
        screen: "agent",
      });
    } catch (error) {
      setRuntimeStatus("error");
      setRuntimeError(readError(error));
      setPhase("failed");
    }
  }

  function askAgent(nextQuestion: string) {
    void submitQuestion(nextQuestion);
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
    } catch (error) {
      setRuntimeError(readError(error));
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
    } catch (error) {
      if (requestId !== artifactRequestRef.current || activeRunIdRef.current !== nextRunId) return;
      setArtifactsStatus("error");
      setArtifactsError(readError(error));
    }
  }

  async function retryArtifacts() {
    if (activeRun) await loadArtifacts(activeRun.run_id);
  }

  const value: WorkbenchContextValue = {
      screen,
      setScreen,
      imported,
      activeLog,
      uploadStatus,
      uploadError,
      uploadEventLog,
      recentLogs,
      recentLogsStatus,
      recentLogsError,
      loadRecentLogs,
      openUploadedLog,
      deleteUploadedLog,
      preview,
      previewStatus,
      previewError,
      mappingStatus,
      mappingError,
      confirmColumnMapping,
      confirmMilestoneConversion,
      processContextStatus,
      processContextError,
      updateProcessContext,
      inferLogProcessContext,
      profile,
      profileStatus,
      profileError,
      retryProfile,
      processMap,
      processMapMetric,
      processMapStatus,
      processMapError,
      setProcessMapMetric,
      retryProcessMap,
      cases,
      casesStatus,
      casesError,
      casesOffset,
      selectedCaseFilterKey,
      caseFilterContext,
      setCaseFilter,
      applyCaseFilterContext,
      loadCasesPage,
      selectedCase,
      selectedCaseStatus,
      selectedCaseError,
      selectCase,
      variants,
      variantsStatus,
      variantsError,
      retryVariants,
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
      retryArtifacts,
      phase,
      question,
      answer,
      conversation,
      runId,
      askAgent,
      stopAgentRun,
    };

  return <WorkbenchContext.Provider value={value}>{children}</WorkbenchContext.Provider>;
}

function readScreen(value: string | null): ScreenId | null {
  const screens: ScreenId[] = ["import", "logs", "map", "statistics", "cases", "agent", "artifacts", "settings"];
  return value && screens.includes(value as ScreenId) ? (value as ScreenId) : null;
}

function readError(error: unknown): string {
  return errorMessage(error, "Request failed. Check that the backend is running.");
}

export function useWorkbench() {
  const value = useContext(WorkbenchContext);
  if (!value) throw new Error("useWorkbench must be used within WorkbenchProvider");
  return value;
}
