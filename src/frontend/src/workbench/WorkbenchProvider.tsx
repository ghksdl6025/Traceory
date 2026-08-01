import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { decideApproval, getApproval } from "../api/approvals";
import { getRunArtifacts } from "../api/artifacts";
import { getCaseDetail, getCases } from "../api/cases";
import { errorMessage } from "../api/client";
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
import { getRun } from "../api/runs";
import { submitRuntimeQuery } from "../api/runtime";
import { decideToolProposal, getToolProposal } from "../api/toolProposals";
import { getVariants } from "../api/variants";
import { useRunPolling } from "../hooks/useRunPolling";
import type {
  ApprovalResponse,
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
  uploadEventLog: (file: File) => Promise<void>;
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
  submitQuestion: (question: string) => Promise<void>;
  pollingError: string;
  approval: ApprovalResponse | null;
  approvalStatus: LoadStatus;
  approvalError: string;
  submitApprovalDecision: (decision: "approve" | "reject" | "skip") => Promise<void>;
  toolProposal: ToolProposalResponse | null;
  toolProposalStatus: LoadStatus;
  toolProposalError: string;
  submitToolProposalDecision: (decision: "approve" | "reject" | "skip") => Promise<void>;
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
};

type AgentMessage = {
  role: "user" | "assistant";
  text: string;
  runId?: string;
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
  const [pollingRunId, setPollingRunId] = useState<string | null>(null);
  const [approval, setApproval] = useState<ApprovalResponse | null>(null);
  const [approvalStatus, setApprovalStatus] = useState<LoadStatus>("idle");
  const [approvalError, setApprovalError] = useState("");
  const [toolProposal, setToolProposal] = useState<ToolProposalResponse | null>(null);
  const [toolProposalStatus, setToolProposalStatus] = useState<LoadStatus>("idle");
  const [toolProposalError, setToolProposalError] = useState("");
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

  const imported = activeLog !== null;
  const polled = useRunPolling(pollingRunId);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const logId = params.get("log_id");
    if (logId) void loadExistingLog(logId, params);
    else void loadRecentLogs();
  }, []);

  useEffect(() => {
    const run = polled.run;
    if (!run) return;
    setActiveRun(run);
    setPhase(run.lifecycle_status === "completed" ? "completed" : run.lifecycle_status);
    setAnswer(run.answer ?? "");
    if ((run.lifecycle_status === "completed" || run.lifecycle_status === "failed") && run.answer) {
      setConversation((messages) =>
        messages.some((message) => message.role === "assistant" && message.runId === run.run_id)
          ? messages
          : [
              ...messages,
              {
                role: "assistant",
                text: run.answer ?? "",
                runId: run.run_id,
              },
            ],
      );
    }
    if (run.lifecycle_status === "completed" || run.lifecycle_status === "failed") {
      setPollingRunId(null);
    }
  }, [polled.run]);

  useEffect(() => {
    if (!activeRun) return;
    void loadArtifacts(activeRun.run_id);
    void loadApproval(activeRun.approval_id);
    void loadToolProposal(activeRun.tool_proposal_id);
  }, [activeRun?.run_id, activeRun?.approval_id, activeRun?.tool_proposal_id]);

  useEffect(() => {
    activeLogIdRef.current = activeLog?.log_id ?? null;
  }, [activeLog?.log_id]);

  async function uploadEventLog(file: File) {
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
    setActiveRun(null);
    setPollingRunId(null);
    setApproval(null);
    setToolProposal(null);
    setArtifacts([]);
    setConversation([]);
    setConversationId(null);
    try {
      const log = await uploadLog(file);
      setActiveLog(log);
      setUploadStatus("loaded");
      setScreen("import");
      await Promise.all([loadPreview(log.log_id), loadProfile(log.log_id)]);
      await loadRecentLogs();
    } catch (error) {
      setUploadStatus("error");
      setUploadError(readError(error));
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
    await loadExistingLog(logId, new URLSearchParams());
  }

  async function deleteUploadedLog(logId: string) {
    await deleteLog(logId);
    setRecentLogs((logs) => logs.filter((log) => log.log_id !== logId));
    if (activeLog?.log_id === logId) setActiveLog(null);
  }

  async function confirmColumnMapping(mapping: LogColumnMapping) {
    if (!activeLog || mappingStatus === "loading") return;
    setMappingStatus("loading");
    setMappingError("");
    setProcessContextError("");
    try {
      const log = await saveColumnMapping(activeLog.log_id, mapping);
      setActiveLog(log);
      setSelectedCaseFilterKey("all");
      setCaseFilterContext({ preset: "all" });
      setCasesOffset(0);
      setSelectedCase(null);
      setScreen("map");
      await Promise.all([
        loadProfile(log.log_id),
        loadProcessMap(log.log_id, processMapMetric, { preset: "all" }),
      ]);
      setMappingStatus("loaded");
      void refreshProcessContext(log.log_id);
      void Promise.all([
        loadCases(log.log_id, 0, { preset: "all" }),
        loadVariants(log.log_id),
      ]);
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
      setSelectedCaseFilterKey("all");
      setCaseFilterContext({ preset: "all" });
      setCasesOffset(0);
      setSelectedCase(null);
      setScreen("map");
      await Promise.all([
        loadProfile(log.log_id),
        loadProcessMap(log.log_id, processMapMetric, { preset: "all" }),
      ]);
      setMappingStatus("loaded");
      void refreshProcessContext(log.log_id);
      void Promise.all([
        loadCases(log.log_id, 0, { preset: "all" }),
        loadVariants(log.log_id),
        loadRecentLogs(),
      ]);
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
    try {
      const requestedMetric = params.get("metric") === "performance" ? "performance" : "frequency";
      const requestedScreen = readScreen(params.get("screen"));
      const log = await getLog(logId);
      setProcessMapMetricState(requestedMetric);
      setCaseFilterContext({ preset: "all" });
      setSelectedCaseFilterKey("all");
      setActiveLog(log);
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
      const caseId = params.get("case_id");
      if (caseId) await loadCaseDetail(log.log_id, caseId);
      const requestedRunId = params.get("run_id");
      if (requestedRunId) await loadExistingRun(requestedRunId);
    } catch (error) {
      setUploadStatus("error");
      setUploadError(readError(error));
    }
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

  async function loadExistingRun(nextRunId: string) {
    const run = await getRun(nextRunId);
    setActiveRun(run);
    setRunId(run.run_id);
    setQuestion(run.question);
    setAnswer(run.answer ?? "");
    setPhase(run.lifecycle_status);
  }

  async function submitQuestion(nextQuestion: string) {
    if (!activeLog || runtimeStatus === "loading") return;
    setQuestion(nextQuestion);
    setAnswer("");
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
    } catch (error) {
      setRuntimeStatus("error");
      setRuntimeError(readError(error));
      setPhase("failed");
    }
  }

  function askAgent(nextQuestion: string) {
    void submitQuestion(nextQuestion);
  }

  async function loadArtifacts(nextRunId: string) {
    setArtifactsStatus("loading");
    setArtifactsError("");
    try {
      const response = await getRunArtifacts(nextRunId);
      setArtifacts(response.artifacts);
      setArtifactsStatus("loaded");
    } catch (error) {
      setArtifactsStatus("error");
      setArtifactsError(readError(error));
    }
  }

  async function retryArtifacts() {
    if (activeRun) await loadArtifacts(activeRun.run_id);
  }

  async function loadApproval(approvalId?: string | null) {
    if (!approvalId) {
      setApproval(null);
      setApprovalStatus("idle");
      return;
    }
    setApprovalStatus("loading");
    setApprovalError("");
    try {
      setApproval(await getApproval(approvalId));
      setApprovalStatus("loaded");
    } catch (error) {
      setApprovalStatus("error");
      setApprovalError(readError(error));
    }
  }

  async function submitApprovalDecision(decision: "approve" | "reject" | "skip") {
    if (!activeRun?.approval_id || approvalStatus === "loading") return;
    setApprovalStatus("loading");
    setApprovalError("");
    try {
      setApproval(await decideApproval(activeRun.approval_id, decision));
      setApprovalStatus("loaded");
    } catch (error) {
      setApprovalStatus("error");
      setApprovalError(readError(error));
    }
  }

  async function loadToolProposal(proposalId?: string | null) {
    if (!proposalId) {
      setToolProposal(null);
      setToolProposalStatus("idle");
      return;
    }
    setToolProposalStatus("loading");
    setToolProposalError("");
    try {
      setToolProposal(await getToolProposal(proposalId));
      setToolProposalStatus("loaded");
    } catch (error) {
      setToolProposalStatus("error");
      setToolProposalError(readError(error));
    }
  }

  async function submitToolProposalDecision(decision: "approve" | "reject" | "skip") {
    if (!activeRun?.tool_proposal_id || toolProposalStatus === "loading") return;
    setToolProposalStatus("loading");
    setToolProposalError("");
    try {
      setToolProposal(await decideToolProposal(activeRun.tool_proposal_id, decision));
      setToolProposalStatus("loaded");
    } catch (error) {
      setToolProposalStatus("error");
      setToolProposalError(readError(error));
    }
  }

  const value = useMemo(
    () => ({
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
      submitQuestion,
      pollingError: polled.error,
      approval,
      approvalStatus,
      approvalError,
      submitApprovalDecision,
      toolProposal,
      toolProposalStatus,
      toolProposalError,
      submitToolProposalDecision,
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
    }),
    [
      screen,
      imported,
      activeLog,
      uploadStatus,
      uploadError,
      recentLogs,
      recentLogsStatus,
      recentLogsError,
      activeLog?.log_id,
      preview,
      previewStatus,
      previewError,
      mappingStatus,
      mappingError,
      processContextStatus,
      processContextError,
      profile,
      profileStatus,
      profileError,
      processMap,
      processMapMetric,
      processMapStatus,
      processMapError,
      cases,
      casesStatus,
      casesError,
      casesOffset,
      selectedCaseFilterKey,
      caseFilterContext,
      selectedCase,
      selectedCaseStatus,
      selectedCaseError,
      variants,
      variantsStatus,
      variantsError,
      activeRun,
      runtimeStatus,
      runtimeError,
      polled.error,
      approval,
      approvalStatus,
      approvalError,
      toolProposal,
      toolProposalStatus,
      toolProposalError,
      artifacts,
      artifactsStatus,
      artifactsError,
      phase,
      question,
      answer,
      conversation,
      runId,
    ],
  );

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
