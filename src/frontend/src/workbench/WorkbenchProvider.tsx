import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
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
import { getVariants } from "../api/variants";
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
import { readCaseFilterFromUrl } from "./caseFilterUrl";
import { type AgentPhase, type ScreenId } from "./workbenchTypes";
import { useWorkbenchRuntime, type AgentMessage, type LoadStatus } from "./useWorkbenchRuntime";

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
  const activeLogIdRef = useRef<string | null>(null);
  const runtime = useWorkbenchRuntime({ activeLog, activeLogIdRef, caseFilterContext, setScreen });

  const imported = activeLog !== null;

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const logId = params.get("log_id");
    if (logId) {
      void loadRecentLogs();
      void loadExistingLog(logId, params);
    } else void loadRecentLogs();
  }, []);

  useEffect(() => {
    activeLogIdRef.current = activeLog?.log_id ?? null;
  }, [activeLog?.log_id]);

  async function uploadEventLog(file: File) {
    replaceCurrentRunUrl({ runId: null });
    runtime.reset(true);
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
    runtime.reset(true);
    replaceCurrentRunUrl({ runId: null, logId });
    await loadExistingLog(logId, new URLSearchParams());
  }

  async function deleteUploadedLog(logId: string) {
    await deleteLog(logId);
    setRecentLogs((logs) => logs.filter((log) => log.log_id !== logId));
    if (activeLog?.log_id === logId) {
      forgetLastOpenedLog(logId);
      runtime.reset(true);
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
      const requestedFilter = readCaseFilterFromUrl(params);
      log = await getLog(logId);
      setProcessMapMetricState(requestedMetric);
      setCaseFilterContext(requestedFilter);
      setSelectedCaseFilterKey(requestedFilter.preset ?? "custom");
      setActiveLog(log);
      rememberLastOpenedLog(log.log_id);
      activeLogIdRef.current = log.log_id;
      setUploadStatus("loaded");
      setScreen(requestedScreen ?? "map");
      await Promise.all([
        loadPreview(log.log_id),
        loadProfile(log.log_id, requestedFilter),
        loadProcessMap(log.log_id, requestedMetric, requestedFilter),
      ]);
      void Promise.all([
        loadCases(log.log_id, 0, requestedFilter),
        loadVariants(log.log_id, requestedFilter),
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
    if (requestedRunId) await runtime.loadExistingRun(requestedRunId, log.log_id);
  }

  async function retryProfile() {
    if (activeLog) await loadProfile(activeLog.log_id, caseFilterContext);
  }

  async function retryProcessMap() {
    if (activeLog) await loadProcessMap(activeLog.log_id, processMapMetric, caseFilterContext);
  }

  function setProcessMapMetric(metric: ProcessMapMetric) {
    setProcessMapMetricState(metric);
    if (activeLog) void loadProcessMap(activeLog.log_id, metric, caseFilterContext);
  }

  async function loadProfile(logId: string, filterContext: CaseFilterContext = { preset: "all" }) {
    setProfileStatus("loading");
    setProfileError("");
    try {
      setProfile(await getLogProfile(logId, filterContext));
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
    if (!activeLog) return;
    setProfileStatus("loading");
    setCasesStatus("loading");
    setProcessMapStatus("loading");
    setVariantsStatus("loading");
    setProfileError("");
    setCasesError("");
    setProcessMapError("");
    setVariantsError("");
    try {
      const [nextProfile, nextCases, nextMap, nextVariants] = await Promise.all([
        getLogProfile(activeLog.log_id, filterContext),
        getCases(activeLog.log_id, 50, 0, filterContext),
        getProcessMap(activeLog.log_id, processMapMetric, filterContext),
        getVariants(activeLog.log_id, 20, 0, filterContext),
      ]);
      setProfile(nextProfile);
      setCases(nextCases);
      setProcessMap(nextMap);
      setVariants(nextVariants);
      setCasesOffset(0);
      setSelectedCase(null);
      setCaseFilterContext(filterContext);
      setSelectedCaseFilterKey(filterContext.preset ?? "custom");
      setProfileStatus("loaded");
      setCasesStatus("loaded");
      setProcessMapStatus("loaded");
      setVariantsStatus("loaded");
    } catch {
      setProfileStatus(profile ? "loaded" : "error");
      setCasesStatus(cases ? "loaded" : "error");
      setProcessMapStatus(processMap ? "loaded" : "error");
      setVariantsStatus(variants ? "loaded" : "error");
      throw new Error(tr(
        "Filters were not applied. Your previous scope is still shown. Check your connection and try again.",
        "Die Filter wurden nicht angewendet. Der vorherige Umfang bleibt sichtbar. Prüfen Sie die Verbindung und versuchen Sie es erneut.",
      ));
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
      activeRun: runtime.activeRun,
      runtimeStatus: runtime.runtimeStatus,
      runtimeError: runtime.runtimeError,
      runRestoreStatus: runtime.runRestoreStatus,
      submitQuestion: runtime.submitQuestion,
      pollingError: runtime.pollingError,
      approval: runtime.approval,
      approvalStatus: runtime.approvalStatus,
      approvalError: runtime.approvalError,
      submitApprovalDecision: runtime.submitApprovalDecision,
      toolProposal: runtime.toolProposal,
      toolProposalStatus: runtime.toolProposalStatus,
      toolProposalError: runtime.toolProposalError,
      toolProposalNotice: runtime.toolProposalNotice,
      submitToolProposalDecision: runtime.submitToolProposalDecision,
      artifacts: runtime.artifacts,
      artifactsStatus: runtime.artifactsStatus,
      artifactsError: runtime.artifactsError,
      retryArtifacts: runtime.retryArtifacts,
      phase: runtime.phase,
      question: runtime.question,
      answer: runtime.answer,
      conversation: runtime.conversation,
      runId: runtime.runId,
      askAgent: runtime.askAgent,
      stopAgentRun: runtime.stopAgentRun,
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
