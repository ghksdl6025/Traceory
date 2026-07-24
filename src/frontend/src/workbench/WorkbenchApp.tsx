import { useEffect, useMemo, useRef, useState, type DragEvent, type FocusEvent, type MouseEvent, type ReactNode } from "react";
import {
  Background,
  BaseEdge,
  Controls,
  EdgeLabelRenderer,
  getSmoothStepPath,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type EdgeProps,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";import {
  ArrowUp,
  Bot,
  CheckCircle2,
  Database,
  FilePlus2,
  FileText,
  FolderOpen,
  LoaderCircle,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { artifactUrl } from "../api/artifacts";
import { getCaseFilterOptions } from "../api/cases";
import { getHealth, type HealthResponse } from "../api/health";
import {
  clearRuntimeArtifacts,
  clearStorageCaches,
  getAppSettings,
  getStorageStatus,
  updateAppSettings,
  type AppSettings,
  type StorageAreaStatus,
} from "../api/settings";
import { compareVariants } from "../api/variants";
import { deleteDocument, listDocuments, uploadDocument, type DocumentRecord } from "../api/documents";
import { artifactRows, formatBytes } from "../adapters/artifactAdapter";
import { adaptProcessMap, type WorkbenchFlowNode, type WorkbenchMapEdgeData } from "../adapters/processMapAdapter";
import { adaptProfile, formatSeconds } from "../adapters/profileAdapter";
import { runStatusLabel } from "../adapters/runAdapter";
import type {
  CaseFilterContext,
  CaseFilterMetadataResponse,
  CaseFilterOption,
  LogColumnMapping,
  LogUploadResponse,
  ProcessMapMetric,
  VariantListResponse,
  VariantComparisonResponse,
  VariantSummary,
} from "../types/api";
import { OnboardingGuide } from "./OnboardingGuide";
import { useWorkbench } from "./WorkbenchProvider";
import { type ScreenId } from "./workbenchTypes";

const primaryScreens: Array<[ScreenId, string]> = [
  ["import", "Import"],
  ["map", "Overview"],
  ["agent", "Agent"],
  ["cases", "Cases"],
];

const nodeTypes = {
  processActivity: ProcessActivityNode,
  processTerminal: ProcessTerminalNode,
};

const edgeTypes = {
  processEdge: ProcessEdge,
};

const ONBOARDING_STORAGE_KEY = "agentic-process-analyst:onboarding-complete";

export function WorkbenchApp() {
  const { screen, setScreen, imported, phase, activeLog, activeRun } = useWorkbench();
  const screenLabel = screen === "map" || screen === "statistics" ? "Overview" :
    primaryScreens.find(([id]) => id === screen)?.[1] ??
    (screen === "logs" ? "History" : screen === "settings" ? "Settings" : "Run files");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState(false);
  const [showOnboarding, setShowOnboarding] = useState(
    () => window.localStorage.getItem(ONBOARDING_STORAGE_KEY) !== "true",
  );

  function finishOnboarding() {
    window.localStorage.setItem(ONBOARDING_STORAGE_KEY, "true");
    setShowOnboarding(false);
  }

  function refreshHealth() {
    return getHealth()
      .then((nextHealth) => {
        setHealth(nextHealth);
        setHealthError(false);
      })
      .catch(() => setHealthError(true));
  }

  useEffect(() => {
    void refreshHealth();
  }, []);

  return (
    <div className="workbench-shell">
      <aside className="nav-rail">
        <img className="brand-mark" src="/traceory-icon.svg" alt="Traceory" title="Traceory" />
        {primaryScreens.map(([id, label]) => (
          <button
            className={screen === id || (id === "map" && screen === "statistics") ? "nav-item active" : "nav-item"}
            disabled={!imported && id !== "import"}
            key={id}
            onClick={() => setScreen(id)}
            type="button"
          >
            {label}
          </button>
        ))}
      </aside>

      <div className="workbench-main">
        <header className="workbench-header">
          <div>
            <p className="eyebrow">{screenLabel}</p>
            <h1>Agentic Process Analyst</h1>
            <p>{activeLog?.original_filename ?? "Upload a CSV or XLSX event log to begin"}</p>
          </div>
          <div className="status-row">
            <StatusPill
              tone={healthError ? "danger" : "success"}
              label={healthError ? "System offline" : "System online"}
            />
            <StatusPill
              tone={health?.ai_configured ? "success" : "warning"}
              label={health?.ai_configured ? `AI ready: ${health.ai_model}` : "AI key not set"}
            />
            {(phase === "queued" || phase === "running") && (
              <StatusPill tone="info" label="Analyzing" />
            )}
            {activeRun?.approval_id && <span className="pill warning">Approval needed</span>}
            <button className="ghost icon-button" onClick={() => setScreen("logs")} type="button">History</button>
            <button className="ghost icon-button" onClick={() => setScreen("settings")} type="button" aria-label="Settings">Settings</button>
          </div>
        </header>

        <main className="workbench-content">
          {screen === "import" && <ImportScreen />}
          {screen === "logs" && <LogsScreen />}
          {screen === "map" && <MapScreen />}
          {screen === "statistics" && <StatisticsScreen />}
          {screen === "cases" && <CasesScreen />}
          {screen === "agent" && <AgentScreen />}
          {screen === "artifacts" && <ArtifactsScreen />}
          {screen === "settings" && (
            <SettingsScreen onSaved={refreshHealth} onStartOnboarding={() => setShowOnboarding(true)} />
          )}
        </main>
      </div>
      {showOnboarding && (
        <OnboardingGuide
          aiConfigured={health?.ai_configured}
          model={health?.ai_model}
          onFinish={finishOnboarding}
          onOpenSettings={() => {
            finishOnboarding();
            setScreen("settings");
          }}
        />
      )}
    </div>
  );
}

function SettingsScreen({
  onSaved,
  onStartOnboarding,
}: {
  onSaved: () => Promise<void>;
  onStartOnboarding: () => void;
}) {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [apiKey, setApiKey] = useState("");
  const [model, setModel] = useState("gpt-5.5");
  const [status, setStatus] = useState("");

  useEffect(() => {
    getAppSettings().then((next) => {
      setSettings(next);
      setModel(next.openai_model);
    }).catch((error) => setStatus(readUiError(error)));
  }, []);

  async function saveSettings() {
    setStatus("Saving...");
    try {
      const next = await updateAppSettings({
        openai_api_key: apiKey || undefined,
        openai_model: model,
      });
      setSettings(next);
      setModel(next.openai_model);
      setApiKey("");
      await onSaved();
      setStatus("Settings saved.");
    } catch (error) {
      setStatus(readUiError(error));
    }
  }

  async function clearKey() {
    setStatus("Clearing key...");
    try {
      const next = await updateAppSettings({ clear_openai_api_key: true, openai_model: model });
      setSettings(next);
      await onSaved();
      setStatus("API key cleared.");
    } catch (error) {
      setStatus(readUiError(error));
    }
  }

  return (
    <section className="settings-layout">
      <PageIntro title="Settings" description="Configure the AI provider used for web evidence and agent follow-up." />
      <section className="panel settings-card">
        <h3>AI provider</h3>
        <p className="muted">
          API keys are stored locally with Windows DPAPI encryption. The key is never shown after saving.
        </p>
        <label>
          OpenAI API key
          <input
            autoComplete="off"
            onChange={(event) => setApiKey(event.target.value)}
            placeholder={settings?.openai_api_key_configured ? "Key is saved. Enter a new key to replace it." : "sk-..."}
            type="password"
            value={apiKey}
          />
        </label>
        <label>
          Model
          <select onChange={(event) => setModel(event.target.value)} value={model}>
            {(settings?.openai_model_choices ?? [model]).map((choice) => (
              <option key={choice} value={choice}>{choice}</option>
            ))}
          </select>
        </label>
        <div className="button-row">
          <button onClick={saveSettings} type="button">Save settings</button>
          <button className="ghost" disabled={!settings?.openai_api_key_configured} onClick={clearKey} type="button">Clear API key</button>
        </div>
        <div className="settings-summary">
          <Metric label="API key" value={settings?.openai_api_key_configured ? "Configured" : "Not set"} />
          <Metric label="Encryption" value={settings?.encryption ?? "windows_dpapi"} />
          <Metric label="Model" value={settings?.openai_model ?? model} />
        </div>
        {status && <p className="muted">{status}</p>}
      </section>
      <section className="panel settings-card">
        <h3>Help & onboarding</h3>
        <p className="muted">Review the short guide to importing a log and using optional AI features.</p>
        <button className="ghost" onClick={onStartOnboarding} type="button">Replay guide</button>
      </section>
      <StorageMaintenancePanel />
    </section>
  );
}

function StorageMaintenancePanel() {
  const [areas, setAreas] = useState<StorageAreaStatus[]>([]);
  const [status, setStatus] = useState("");

  async function refresh() {
    try {
      setAreas((await getStorageStatus()).areas);
    } catch (error) {
      setStatus(readUiError(error));
    }
  }

  useEffect(() => {
    void refresh();
  }, []);

  async function clearCaches() {
    setStatus("Clearing caches...");
    await clearStorageCaches();
    await refresh();
    setStatus("Caches cleared.");
  }

  async function clearRuntime() {
    setStatus("Clearing runtime artifacts...");
    await clearRuntimeArtifacts();
    await refresh();
    setStatus("Runtime artifacts cleared. Uploaded logs and documents were kept.");
  }

  return (
    <section className="panel settings-card">
      <h3>Local storage</h3>
      <p className="muted">Uploaded logs and documents are user data. Caches and run artifacts can be safely rebuilt.</p>
      <div className="storage-area-list">
        {areas.map((area) => (
          <div key={area.name} className="storage-area-row">
            <span>{area.name}</span>
            <strong>{formatBytes(area.size_bytes)}</strong>
            <small>{area.kind.replace("_", " ")}</small>
          </div>
        ))}
      </div>
      <div className="button-row">
        <button className="ghost" onClick={() => void clearCaches()} type="button">Clear caches</button>
        <button className="ghost" onClick={() => void clearRuntime()} type="button">Clear run artifacts</button>
      </div>
      {status && <p className="muted">{status}</p>}
    </section>
  );
}

function StatusPill({ label, tone }: { label: string; tone: "success" | "warning" | "danger" | "info" }) {
  return (
    <span className={`status-pill ${tone}`}>
      <span aria-hidden="true" />
      {label}
    </span>
  );
}

function ImportScreen() {
  const {
    activeLog,
    uploadEventLog,
    uploadStatus,
    uploadError,
    preview,
    previewStatus,
    previewError,
    mappingStatus,
    mappingError,
    confirmColumnMapping,
    profile,
  } = useWorkbench();
  const [file, setFile] = useState<File | null>(null);
  const [mapping, setMapping] = useState<LogColumnMapping>(emptyMapping);
  const [activeImportStep, setActiveImportStep] = useState(1);
  const stepTrackRef = useRef<HTMLDivElement | null>(null);
  const mappingRef = useRef<HTMLElement | null>(null);
  const uploading = uploadStatus === "loading";
  const savingMapping = mappingStatus === "loading";
  const previewColumns = preview?.columns ?? activeLog?.columns ?? [];
  const canConfirmMapping = Boolean(mapping.case_id_column && mapping.activity_column && mapping.timestamp_column);

  useEffect(() => {
    if (!activeLog) {
      setMapping(emptyMapping);
      return;
    }
    setMapping({
      case_id_column: activeLog.column_mapping?.case_id_column ?? activeLog.detected_case_column ?? null,
      activity_column: activeLog.column_mapping?.activity_column ?? activeLog.detected_activity_column ?? null,
      timestamp_column: activeLog.column_mapping?.timestamp_column ?? activeLog.detected_timestamp_column ?? null,
      resource_column: activeLog.column_mapping?.resource_column ?? activeLog.detected_resource_column ?? null,
    });
  }, [activeLog]);

  useEffect(() => {
    if (activeLog && previewStatus === "loaded") {
      scrollImportStep(3);
    }
  }, [activeLog, previewStatus]);

  async function submitUpload() {
    if (!file || uploading) return;
    await uploadEventLog(file);
  }

  function acceptDroppedFile(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    const dropped = event.dataTransfer.files[0];
    if (dropped) setFile(dropped);
  }

  function setMappingColumn(key: keyof LogColumnMapping, value: string) {
    setMapping((current) => ({ ...current, [key]: value || null }));
  }

  function scrollImportStep(step: number) {
    const track = stepTrackRef.current;
    setActiveImportStep(step);
    if (track) track.scrollTo({ left: (step - 1) * track.clientWidth, behavior: "smooth" });
  }

  function syncImportStep() {
    const track = stepTrackRef.current;
    if (!track) return;
    setActiveImportStep(Math.round(track.scrollLeft / track.clientWidth) + 1);
  }

  return (
    <section className="import-screen">
      <div className="hero-copy">
        <h2>Upload an event log</h2>
        <p>Start with a local CSV or XLSX file. The backend profiles the log and prepares the process map, cases, and variants.</p>
      </div>

      <div className="import-step-dots" aria-label="Import steps">
        {[1, 2, 3].map((step) => (
          <button
            aria-label={`Go to import step ${step}`}
            className={activeImportStep === step ? "active" : ""}
            key={step}
            onClick={() => scrollImportStep(step)}
            type="button"
          />
        ))}
      </div>

      <div className="import-step-track" onScroll={syncImportStep} ref={stepTrackRef}>
        <section className="import-step">
          <section className="panel upload-panel">
            <p className="eyebrow">Step 1</p>
            <h3>Choose a CSV or XLSX file</h3>
            <label
              className="drop-target"
              onDragOver={(event) => event.preventDefault()}
              onDrop={acceptDroppedFile}
            >
              <strong>{file ? file.name : "Drop CSV or XLSX here"}</strong>
              <span>{file ? "Ready to upload" : "or click to browse your computer"}</span>
              <input
                accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                disabled={uploading}
                onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                type="file"
              />
            </label>
            <button disabled={!file || uploading} onClick={submitUpload} type="button">
              {uploading ? "Uploading..." : "Upload and profile"}
            </button>
            {uploadError && <ErrorMessage message={uploadError} />}
          </section>
        </section>

        <section className="import-step">
          <section className="panel">
            <p className="eyebrow">Step 2</p>
            <h3>Review detected structure</h3>
            {activeLog ? (
              <div className="summary-list">
                <span>{activeLog.original_filename}</span>
                <strong>{activeLog.row_count ?? "Unknown"} rows</strong>
                <span>{activeLog.columns.length} columns</span>
                <span>Log id {activeLog.log_id}</span>
              </div>
            ) : (
              <p className="muted">Upload or open an event log to see detected columns and preview rows.</p>
            )}
          </section>
          {previewStatus === "loading" && <section className="panel">Loading preview...</section>}
          {previewError && <ErrorMessage message={previewError} />}
          {preview && <PreviewTable columns={preview.columns} rows={preview.rows} />}
        </section>

        <div className="import-step">
          {mappingError && <ErrorMessage message={mappingError} />}
          {activeLog ? (
            <>
              <section className="panel mapping-panel" ref={mappingRef}>
                <div>
                  <p className="eyebrow">Step 3</p>
                  <h3>Confirm event-log columns</h3>
                  <p className="muted">
                    Before the app builds a process map, confirm which columns mean case, activity, and time.
                  </p>
                </div>
                <div className="mapping-grid">
                  <MappingSelect
                    columns={previewColumns}
                    label="Case ID"
                    required
                    value={mapping.case_id_column}
                    onChange={(value) => setMappingColumn("case_id_column", value)}
                  />
                  <MappingSelect
                    columns={previewColumns}
                    label="Activity"
                    required
                    value={mapping.activity_column}
                    onChange={(value) => setMappingColumn("activity_column", value)}
                  />
                  <MappingSelect
                    columns={previewColumns}
                    label="Timestamp"
                    required
                    value={mapping.timestamp_column}
                    onChange={(value) => setMappingColumn("timestamp_column", value)}
                  />
                  <MappingSelect
                    columns={previewColumns}
                    label="Resource"
                    value={mapping.resource_column}
                    onChange={(value) => setMappingColumn("resource_column", value)}
                  />
                </div>
                <button
                  disabled={!canConfirmMapping || savingMapping}
                  onClick={() => void confirmColumnMapping(mapping)}
                  type="button"
                >
                  {savingMapping ? "Opening map..." : "Confirm mapping and build workbench"}
                </button>
              </section>
              <Table
                title="Detected columns"
                columns={["Column", "Detected role"]}
                rows={activeLog.columns.map((column) => [column, roleForUploadColumn(column, activeLog, mapping)])}
              />
              {profile && (
                <section className="panel">
                  <h3>Validation</h3>
                  {profile.validation_issues.length ? (
                    <ul>{profile.validation_issues.map((issue) => <li key={issue.code + issue.message}>{issue.severity}: {issue.message}</li>)}</ul>
                  ) : (
                    <p className="muted">No validation issues reported.</p>
                  )}
                </section>
              )}
            </>
          ) : (
            <section className="panel">
              <p className="eyebrow">Step 3</p>
              <h3>Confirm event-log columns</h3>
              <p className="muted">Upload or open a saved log first.</p>
            </section>
          )}
        </div>
      </div>
    </section>
  );
}

function LogsScreen() {
  const {
    activeLog,
    recentLogs,
    recentLogsStatus,
    recentLogsError,
    loadRecentLogs,
    openUploadedLog,
    deleteUploadedLog,
  } = useWorkbench();
  const groupedLogs = groupLogsByFilename(recentLogs);

  async function deleteGroup(group: LogGroup) {
    if (!window.confirm(`Delete ${group.logs.length} saved upload(s) for ${group.filename}?`)) return;
    for (const log of group.logs) await deleteUploadedLog(log.log_id);
    await loadRecentLogs();
  }

  async function deleteAllLogs() {
    if (!recentLogs.length) return;
    if (!window.confirm(`Delete all ${recentLogs.length} saved upload(s)?`)) return;
    for (const log of recentLogs) await deleteUploadedLog(log.log_id);
    await loadRecentLogs();
  }

  return (
    <section className="screen-grid">
      <section className="panel">
        <div className="table-heading">
          <PageIntro title="Saved logs" description="Open an uploaded log without uploading it again." />
          <div className="button-row">
            <button className="ghost" onClick={() => void loadRecentLogs()} type="button">Refresh</button>
            <button
              className="ghost recent-log-delete"
              disabled={!recentLogs.length || recentLogsStatus === "loading"}
              onClick={() => void deleteAllLogs()}
              type="button"
            >
              Delete all
            </button>
          </div>
        </div>
      </section>
      {recentLogsStatus === "loading" && <section className="panel">Loading saved logs...</section>}
      {recentLogsError && <ErrorMessage message={recentLogsError} />}
      <section className="recent-log-list">
        {groupedLogs.map((group) => (
          <article
            className={group.logs.some((log) => log.log_id === activeLog?.log_id) ? "recent-log active" : "recent-log"}
            key={group.filename}
          >
            <div className="recent-log-heading">
              <strong>{group.filename}</strong>
              <span>{group.logs.length}</span>
            </div>
            <span>{fourWordContext(group.latest)}</span>
            <small>{formatShortDateTime(group.latest.created_at)}</small>
            <span className="muted">{group.latest.row_count ?? "Unknown"} rows / {group.latest.columns.length} columns</span>
            <div className="button-row">
              <button onClick={() => void openUploadedLog(group.latest.log_id)} type="button">Open latest</button>
              <button className="ghost recent-log-delete" onClick={() => void deleteGroup(group)} type="button">Delete</button>
            </div>
            {group.logs.length > 1 && (
              <details className="saved-log-versions">
                <summary>{group.logs.length} saved versions</summary>
                {group.logs.map((log) => (
                  <button key={log.log_id} className="ghost" onClick={() => void openUploadedLog(log.log_id)} type="button">
                    v{log.version ?? 1} 쨌 {formatShortDateTime(log.created_at)}
                  </button>
                ))}
              </details>
            )}
          </article>
        ))}
        {!groupedLogs.length && recentLogsStatus !== "loading" && (
          <section className="panel"><p className="muted">No saved uploads yet.</p></section>
        )}
      </section>
    </section>
  );
}

type LogGroup = {
  filename: string;
  latest: LogUploadResponse;
  logs: LogUploadResponse[];
};

function groupLogsByFilename(logs: LogUploadResponse[]): LogGroup[] {
  const groups = new Map<string, LogUploadResponse[]>();
  for (const log of logs) {
    groups.set(log.original_filename, [...(groups.get(log.original_filename) ?? []), log]);
  }
  return [...groups.entries()]
    .map(([filename, items]) => {
      const sorted = [...items].sort((a, b) => b.created_at.localeCompare(a.created_at));
      return {
        filename,
        latest: sorted[0],
        logs: sorted,
      };
    })
    .sort((a, b) => b.latest.created_at.localeCompare(a.latest.created_at));
}

function MapScreen() {
  const {
    setScreen,
    activeLog,
    profile,
    profileStatus,
    processMap,
    processMapMetric,
    processMapStatus,
    processMapError,
    setProcessMapMetric,
    retryProcessMap,
    variants,
    processContextStatus,
    processContextError,
    updateProcessContext,
    inferLogProcessContext,
  } = useWorkbench();
  const [topVariantPaths, setTopVariantPaths] = useState(50);
  const [processContextDraft, setProcessContextDraft] = useState("");
  const [editingProcessContext, setEditingProcessContext] = useState(false);
  const uiProfile = adaptProfile(profile, activeLog);
  const uiMap = useMemo(
    () => adaptProcessMap(processMap, processMapMetric, topVariantPaths, variants),
    [processMap, processMapMetric, topVariantPaths, variants],
  );
  const maxVariantPaths = Math.max(1, Math.min(50, variants?.variants.length ?? processMap?.edges.length ?? 1));
  const loadingProfile = profileStatus === "loading";
  const loadingMap = processMapStatus === "loading" || Boolean(activeLog && !processMap && !processMapError);
  const loadingContext = processContextStatus === "loading";

  useEffect(() => {
    setProcessContextDraft(activeLog?.process_context?.summary ?? "");
  }, [activeLog?.log_id, activeLog?.process_context?.summary]);

  return (
    <div className="map-layout">
      <section className="center-panel">
        <PageIntro title="Overview" description="Understand the process flow, context, and core performance evidence." />
        <OverviewTabs active="map" onChange={setScreen} />
        {activeLog && (
          <section className="process-context-card">
            <div className="process-context-heading">
              <div>
                <h3>Estimated process context</h3>
                <p className="muted">Used as metadata for later agent questions and domain-specific KPI ideas.</p>
              </div>
              <div className="button-row">
                <button
                  className="ghost icon-button"
                  disabled={processContextStatus === "loading"}
                  onClick={() => void inferLogProcessContext()}
                  type="button"
                >
                  {processContextStatus === "loading" ? "Asking AI..." : "Ask AI"}
                </button>
                <button className="ghost icon-button" onClick={() => setEditingProcessContext((value) => !value)} type="button">
                  {"\u270E"} Edit
                </button>
              </div>
            </div>
            {editingProcessContext ? (
              <>
                <textarea
                  aria-label="Process context"
                  onChange={(event) => setProcessContextDraft(event.target.value)}
                  value={processContextDraft}
                />
                <div className="button-row">
                  <button
                    disabled={processContextStatus === "loading"}
                    onClick={() => {
                      void updateProcessContext(processContextDraft);
                      setEditingProcessContext(false);
                    }}
                    type="button"
                  >
                    {processContextStatus === "loading" ? "Saving..." : "Save context"}
                  </button>
                  {processContextError && <span className="error-text">{processContextError}</span>}
                </div>
              </>
            ) : loadingContext ? (
              <LoadingPanel title="Asking AI..." text="Inspecting activity names and log metadata." />
            ) : (
              <p className="process-context-summary">{activeLog.process_context?.summary ?? "No process context yet."}</p>
            )}
            {processContextError && <span className="error-text">{processContextError}</span>}
          </section>
        )}
        <div className="page-toolbar" aria-label="Process map controls">
          <div className="segmented">
            <MetricToggle metric="frequency" active={processMapMetric} onSelect={setProcessMapMetric} />
            <MetricToggle metric="performance" active={processMapMetric} onSelect={setProcessMapMetric} />
          </div>
          <label className="inline-slider">
            Variant paths <strong>{Math.min(topVariantPaths, maxVariantPaths)}</strong>
            <input
              max={maxVariantPaths}
              min={1}
              onChange={(event) => setTopVariantPaths(Number(event.target.value))}
              type="range"
              value={Math.min(topVariantPaths, maxVariantPaths)}
            />
          </label>
        </div>

        {processMapError && <ErrorMessage message={processMapError} onRetry={retryProcessMap} />}

        <div className="map-canvas">
          {loadingMap && <MapLoadingOverlay label="Building process map..." />}
          {uiMap.nodes.length ? (
            <ReactFlow
              edges={uiMap.flowEdges}
              defaultViewport={{ x: 80, y: 40, zoom: 0.95 }}
              key={`${processMap?.selected_filter_key ?? "all"}-${processMapMetric}-${Math.min(topVariantPaths, maxVariantPaths)}-${uiMap.nodes.length}-${uiMap.flowEdges.length}`}
              fitView
              fitViewOptions={{ maxZoom: 1.3, minZoom: 0.04, padding: 0.03 }}
              minZoom={0.04}
              nodes={uiMap.nodes}
              nodesConnectable={false}
              nodesDraggable={false}
              edgeTypes={edgeTypes}
              nodeTypes={nodeTypes}
              proOptions={{ hideAttribution: true }}
            >
              <Background />
              <Controls />
            </ReactFlow>
          ) : !loadingMap && (
            <p className="empty-state">No process map data available.</p>
          )}
        </div>
      </section>
      <aside className="right-panel inspector-panel">
        <h2>Inspector</h2>
        {loadingProfile ? <LoadingMetric label="Cases" /> : <Metric label="Cases" value={uiProfile?.caseCount ?? "Not available"} />}
        {loadingProfile ? <LoadingMetric label="Events" /> : <Metric label="Events" value={uiProfile?.eventCount ?? "Not available"} />}
        {loadingProfile ? <LoadingMetric label="Activities" /> : <Metric label="Activities" value={uiProfile?.activityCount ?? "Not available"} />}
        {loadingMap ? <LoadingMetric label="Edges" /> : <Metric label="Edges" value={String(processMap?.summary.edge_count ?? 0)} />}
        {loadingMap ? <LoadingMetric label="Start activities" /> : <Metric label="Start activities" value={String(processMap?.summary.start_activity_count ?? 0)} />}
        {loadingMap ? <LoadingMetric label="End activities" /> : <Metric label="End activities" value={String(processMap?.summary.end_activity_count ?? 0)} />}
        {uiMap.warnings.length > 0 && (
          <section className="warning-panel">
            <h3>Map warnings</h3>
            <ul>{uiMap.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>
          </section>
        )}
        <TransitionList rows={uiMap.edges.slice(0, 8)} />
      </aside>
    </div>
  );
}

function StatisticsScreen() {
  const { activeLog, profile, profileStatus, profileError, retryProfile, variants, variantsStatus, variantsError, retryVariants, setScreen } = useWorkbench();
  const uiProfile = adaptProfile(profile, activeLog);
  const calculatedKpis = profile?.domain_kpis ?? [];

  if (profileStatus === "loading") return <section className="panel">Loading statistics...</section>;
  if (profileError) return <ErrorMessage message={profileError} onRetry={retryProfile} />;
  if (!uiProfile) return <section className="panel">Upload an event log to view statistics.</section>;

  return (
    <div className="screen-grid">
      <div>
        <PageIntro title="Overview" description="Review the core process measures and most common execution paths." />
        <OverviewTabs active="statistics" onChange={setScreen} />
      </div>
      <section className="panel kpi-grid">
        <Metric className="primary-kpi" label="Cases" value={uiProfile.caseCount} />
        <Metric className="primary-kpi" label="Events" value={uiProfile.eventCount} />
        <Metric className="primary-kpi" label="Activities" value={uiProfile.activityCount} />
        <Metric className="primary-kpi time-range-kpi" label="Time range" value={uiProfile.timeRange} />
        <Metric className="primary-kpi" label="Avg duration" value={uiProfile.averageDuration} />
        <Metric className="primary-kpi" label="Median duration" value={uiProfile.medianDuration} />
      </section>
      {calculatedKpis.length > 0 && (
        <section className="panel domain-kpi-panel">
          <h3>{"\u2605"} Agent-suggested domain KPIs</h3>
          <p className="muted">Calculated when the current event log has enough matching evidence. Hover a card to see the calculation reference.</p>
          <div className="domain-kpi-grid">
            {calculatedKpis.map((kpi) => (
              <article className="domain-kpi-card" key={kpi.label}>
                <span>{"\u2605"} {kpi.label}</span>
                <strong>{kpi.value}</strong>
                <div className="domain-kpi-tooltip">
                  <strong>Reference</strong>
                  <p>{kpi.reference}</p>
                </div>
              </article>
            ))}
          </div>
        </section>
      )}
      <Collapsible title="Top activities" open>
        <Table title="" columns={["Activity", "Events"]} rows={uiProfile.topActivities.slice(0, 5)} />
      </Collapsible>
      {variantsError && <ErrorMessage message={variantsError} onRetry={retryVariants} />}
      <Collapsible title="Variants">
        {variantsStatus === "loading" ? (
          <section className="panel">Loading variants...</section>
        ) : variants ? (
          <VariantTable variants={variants} limit={5} />
        ) : (
          <Table title="" columns={["Sequence", "Cases"]} rows={uiProfile.topVariants.slice(0, 5)} />
        )}
      </Collapsible>
      <Collapsible title="Compare variants">
        <VariantComparisonPanel logId={activeLog?.log_id ?? null} variants={variants} />
      </Collapsible>
      <Collapsible title="Bottleneck candidates">
        <Table title="" columns={["Transition", "Avg waiting"]} rows={uiProfile.bottlenecks.slice(0, 5)} />
      </Collapsible>
    </div>
  );
}

function CasesScreen() {
  const {
    cases,
    casesStatus,
    casesError,
    selectedCaseFilterKey,
    caseFilterContext,
    setCaseFilter,
    applyCaseFilterContext,
    profile,
    activeLog,
    processMap,
    processMapMetric,
    processMapStatus,
    processMapError,
    setProcessMapMetric,
    retryProcessMap,
  } = useWorkbench();
  const selectedFilter = cases?.available_filters.find((filter) => filter.key === selectedCaseFilterKey);
  const maxPaths = Math.max(1, Math.min(200, processMap?.edges.length ?? 1));
  const [visiblePaths, setVisiblePaths] = useState(maxPaths);
  const selectedVisiblePaths = Math.min(visiblePaths, maxPaths);
  const uiMap = useMemo(
    () => adaptProcessMap(processMap, processMapMetric, selectedVisiblePaths, null),
    [processMap, processMapMetric, selectedVisiblePaths],
  );

  useEffect(() => {
    setVisiblePaths(maxPaths);
  }, [maxPaths, selectedCaseFilterKey]);

  return (
    <div className="cases-layout">
      <section className="panel table-panel">
        <PageIntro title="Cases" description="Filter case groups and inspect the filtered process map." />
        <div className="case-filter-card">
          <h3>Filter cases</h3>
          <CaseFilterGroups
            filters={cases?.available_filters ?? []}
            selected={selectedCaseFilterKey}
            onSelect={setCaseFilter}
          />
          <CaseFilterForm
            context={caseFilterContext}
            logId={activeLog?.log_id ?? null}
            onApply={applyCaseFilterContext}
          />
        </div>
        {casesStatus === "loading" && <p className="muted">Loading cases...</p>}
        {casesError && <ErrorMessage message={casesError} />}
        <section className="case-filter-summary">
          <h3>{selectedFilter?.label ?? (selectedCaseFilterKey === "custom" ? "Custom filter" : "All cases")}</h3>
          <strong>{(cases?.filtered_cases ?? 0).toLocaleString()}</strong>
          <p className="muted">matching cases from {(cases?.total_cases ?? 0).toLocaleString()} total cases</p>
          {selectedFilter && <p>{selectedFilter.description}</p>}
          <ActiveFilterSummary context={caseFilterContext} />
          {casesStatus === "loaded" && cases?.filtered_cases === 0 && (
            <p className="empty-guidance">No cases match these filters. Widen the date or duration range, or clear one condition.</p>
          )}
        </section>
      </section>
      <section className="panel case-detail">
        <div className="page-toolbar">
          <div>
            <h3>{selectedFilter?.label ?? (selectedCaseFilterKey === "custom" ? "Custom filter" : "All cases")} process map</h3>
            <p className="muted">This map reflects the selected case filter.</p>
          </div>
          <div className="segmented">
            <MetricToggle metric="frequency" active={processMapMetric} onSelect={setProcessMapMetric} />
            <MetricToggle metric="performance" active={processMapMetric} onSelect={setProcessMapMetric} />
          </div>
          <label className="inline-slider">
            Paths <strong>{selectedVisiblePaths}</strong>
            <input
              max={maxPaths}
              min={1}
              onChange={(event) => setVisiblePaths(Number(event.target.value))}
              type="range"
              value={selectedVisiblePaths}
            />
          </label>
        </div>
        {processMapError && <ErrorMessage message={processMapError} onRetry={retryProcessMap} />}
        <div className="case-map">
          {processMapStatus === "loading" && <MapLoadingOverlay label="Updating filtered map..." />}
          {uiMap.nodes.length ? (
            <ReactFlow
              edges={uiMap.flowEdges}
              key={`${JSON.stringify(processMap?.filter_context)}-${processMapMetric}-${selectedVisiblePaths}-${uiMap.nodes.length}-${uiMap.flowEdges.length}`}
              fitView
              fitViewOptions={{ maxZoom: 1.3, minZoom: 0.04, padding: 0.03 }}
              minZoom={0.04}
              nodes={uiMap.nodes}
              nodesConnectable={false}
              nodesDraggable={false}
              edgeTypes={edgeTypes}
              nodeTypes={nodeTypes}
              proOptions={{ hideAttribution: true }}
            >
              <Background />
              <Controls />
            </ReactFlow>
        ) : (
            <p className="muted">No process map available for this filter.</p>
          )}
        </div>
      </section>
    </div>
  );
}

function CaseFilterForm({
  context,
  logId,
  onApply,
}: {
  context: CaseFilterContext;
  logId: string | null;
  onApply: (context: CaseFilterContext) => Promise<void>;
}) {
  const [metadata, setMetadata] = useState<CaseFilterMetadataResponse | null>(null);
  const [metadataError, setMetadataError] = useState("");
  const [draft, setDraft] = useState({
    startTime: context.start_time ?? "",
    endTime: context.end_time ?? "",
    variant: context.variant ?? "",
    activity: context.activity ?? "",
    minHours: context.min_duration_seconds ? String(context.min_duration_seconds / 3600) : "",
    maxHours: context.max_duration_seconds ? String(context.max_duration_seconds / 3600) : "",
    attributeColumn: context.attribute_column ?? "",
    attributeValue: context.attribute_value ?? "",
  });

  useEffect(() => {
    if (!logId) return;
    getCaseFilterOptions(logId, draft.attributeColumn || undefined)
      .then(setMetadata)
      .catch((error) => setMetadataError(error instanceof Error ? error.message : "Could not load filter choices."));
  }, [logId, draft.attributeColumn]);

  const timeMin = toDateTimeInput(metadata?.time_start);
  const timeMax = toDateTimeInput(metadata?.time_end);
  const durationMinHours = secondsToHours(metadata?.duration_min_seconds);
  const durationMaxHours = secondsToHours(metadata?.duration_max_seconds);
  const invalidTimeRange = Boolean(draft.startTime && draft.endTime && draft.startTime > draft.endTime);
  const invalidDurationRange = Boolean(
    draft.minHours && draft.maxHours && Number(draft.minHours) > Number(draft.maxHours),
  );
  const invalidAttribute = Boolean(draft.attributeColumn && !draft.attributeValue);
  const invalid = invalidTimeRange || invalidDurationRange || invalidAttribute;

  function apply() {
    void onApply({
      start_time: draft.startTime || null,
      end_time: draft.endTime || null,
      variant: draft.variant || null,
      activity: draft.activity || null,
      min_duration_seconds: draft.minHours ? Number(draft.minHours) * 3600 : null,
      max_duration_seconds: draft.maxHours ? Number(draft.maxHours) * 3600 : null,
      attribute_column: draft.attributeColumn || null,
      attribute_value: draft.attributeValue || null,
    });
  }

  function clear() {
    setDraft({
      startTime: "",
      endTime: "",
      variant: "",
      activity: "",
      minHours: "",
      maxHours: "",
      attributeColumn: "",
      attributeValue: "",
    });
    void onApply({ preset: "all" });
  }

  return (
    <details className="advanced-case-filters">
      <summary>More filters</summary>
      <p className="filter-help">Choices and limits come from this event log.</p>
      {metadataError && <ErrorMessage message={metadataError} />}
      <div className="case-filter-fields">
        <label>From<input max={timeMax} min={timeMin} type="datetime-local" value={draft.startTime} onChange={(event) => setDraft({ ...draft, startTime: event.target.value })} /></label>
        <label>To<input max={timeMax} min={timeMin} type="datetime-local" value={draft.endTime} onChange={(event) => setDraft({ ...draft, endTime: event.target.value })} /></label>
        <label>Activity<select value={draft.activity} onChange={(event) => setDraft({ ...draft, activity: event.target.value })}><option value="">Any activity</option>{metadata?.activities.map((item) => <option key={item.value} value={item.value}>{item.value} ({item.case_count})</option>)}</select></label>
        <label>Variant<select value={draft.variant} onChange={(event) => setDraft({ ...draft, variant: event.target.value })}><option value="">Any execution path</option>{metadata?.variants.map((item) => <option key={item.value} value={item.value}>{shortVariant(item.value)} ({item.case_count})</option>)}</select></label>
        <label>Minimum duration (hours)<input max={durationMaxHours} min={durationMinHours} step="0.1" type="number" value={draft.minHours} onChange={(event) => setDraft({ ...draft, minHours: event.target.value })} /></label>
        <label>Maximum duration (hours)<input max={durationMaxHours} min={durationMinHours} step="0.1" type="number" value={draft.maxHours} onChange={(event) => setDraft({ ...draft, maxHours: event.target.value })} /></label>
        <label>Attribute<select value={draft.attributeColumn} onChange={(event) => setDraft({ ...draft, attributeColumn: event.target.value, attributeValue: "" })}><option value="">No attribute</option>{metadata?.attribute_columns.map((column) => <option key={column}>{column}</option>)}</select></label>
        <label>Attribute value<select disabled={!draft.attributeColumn} value={draft.attributeValue} onChange={(event) => setDraft({ ...draft, attributeValue: event.target.value })}><option value="">Choose a value</option>{metadata?.attribute_values.map((item) => <option key={item.value} value={item.value}>{item.value} ({item.case_count})</option>)}</select></label>
      </div>
      <div className="filter-presets">
        <button onClick={() => setDraft({ ...draft, startTime: timeMin, endTime: timeMax })} type="button">Entire log</button>
        {metadata?.duration_p50_seconds != null && <button onClick={() => setDraft({ ...draft, minHours: secondsToHours(metadata.duration_p50_seconds) })} type="button">At least median</button>}
        {metadata?.duration_p80_seconds != null && <button onClick={() => setDraft({ ...draft, minHours: secondsToHours(metadata.duration_p80_seconds) })} type="button">Slowest 20%</button>}
        {metadata?.duration_p95_seconds != null && <button onClick={() => setDraft({ ...draft, minHours: secondsToHours(metadata.duration_p95_seconds) })} type="button">Slowest 5%</button>}
      </div>
      {invalid && <p className="filter-validation">Check the selected range and complete the attribute value.</p>}
      <div className="filter-actions">
        <button className="primary-button" disabled={invalid} onClick={apply} type="button">Apply filters</button>
        <button onClick={clear} type="button">Clear</button>
      </div>
    </details>
  );
}

function ActiveFilterSummary({ context }: { context: CaseFilterContext }) {
  const labels = [
    context.start_time && `From ${formatShortDateTime(context.start_time)}`,
    context.end_time && `To ${formatShortDateTime(context.end_time)}`,
    context.activity && `Activity: ${context.activity}`,
    context.variant && `Variant: ${shortVariant(context.variant)}`,
    context.min_duration_seconds != null && `Min ${formatSeconds(context.min_duration_seconds)}`,
    context.max_duration_seconds != null && `Max ${formatSeconds(context.max_duration_seconds)}`,
    context.attribute_column && context.attribute_value && `${context.attribute_column}: ${context.attribute_value}`,
  ].filter(Boolean) as string[];
  return labels.length ? <div className="active-filter-chips">{labels.map((label) => <span key={label}>{label}</span>)}</div> : null;
}

function toDateTimeInput(value?: string | null): string {
  return value ? value.slice(0, 16) : "";
}

function secondsToHours(value?: number | null): string {
  return value == null ? "" : String(Math.round(value / 360) / 10);
}

function shortVariant(value: string): string {
  return value.length > 62 ? `${value.slice(0, 59)}...` : value;
}

function AgentScreen() {
  const {
    phase,
    activeLog,
    activeRun,
    runtimeError,
    pollingError,
    conversation,
    cases,
    caseFilterContext,
    askAgent,
    setScreen,
  } = useWorkbench();
  const feedRef = useRef<HTMLDivElement | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);
  const running = phase === "queued" || phase === "running";
  const error = runtimeError || pollingError || activeRun?.error?.message;

  useEffect(() => {
    const feed = feedRef.current;
    if (feed) feed.scrollTo({ top: feed.scrollHeight, behavior: "smooth" });
  }, [conversation.length, phase, error]);

  return (
    <div className="agent-workspace">
      <section className="agent-chat-surface">
        <header className="agent-chat-header">
          <div className="agent-identity">
            <span className="agent-avatar"><Bot size={22} strokeWidth={1.8} /></span>
            <div>
              <span>PROCESS COPILOT</span>
              <h2>Process Analyst</h2>
              <p>Answers grounded in the active event log</p>
            </div>
          </div>
          <div className="agent-header-actions">
            <span className="agent-scope-pill">
              <Database size={15} />
              {cases ? `${cases.filtered_cases.toLocaleString()} cases in scope` : "Loading scope"}
            </span>
            {activeRun && (
              <button className="ghost compact-icon-button" onClick={() => setScreen("artifacts")} title="Open run files" type="button">
                <FolderOpen size={17} />
                Run files
              </button>
            )}
          </div>
        </header>

        <div className={`agent-conversation-feed ${conversation.length ? "" : "empty"}`} ref={feedRef}>
          {!conversation.length && !running && (
            <AgentWelcome onPrompt={askAgent} processName={activeLog?.process_context?.summary} />
          )}

          {conversation.map((message, index) => (
            <div className={`agent-message-row ${message.role}`} key={`${message.role}-${index}-${message.runId ?? ""}`}>
              {message.role === "assistant" && <span className="message-avatar"><Bot size={17} /></span>}
              <article className="agent-message">
                <span className="message-author">{message.role === "user" ? "You" : "Process Analyst"}</span>
                <p>{message.text}</p>
                {message.role === "assistant" && message.runId && (
                  <span className="message-result-status"><CheckCircle2 size={14} /> Analysis complete</span>
                )}
              </article>
            </div>
          ))}

          {running && (
            <div className="agent-message-row assistant">
              <span className="message-avatar active"><LoaderCircle size={17} /></span>
              <article className="agent-activity-card">
                <div>
                  <strong>{phase === "queued" ? "Preparing your analysis" : "Analyzing your process"}</strong>
                  <span>
                    {phase === "queued"
                      ? "Setting up the run and analysis scope."
                      : "Collecting evidence and coordinating specialists."}
                  </span>
                </div>
                <div className="agent-activity-steps" aria-label="Analysis in progress">
                  <span className={phase === "queued" ? "active" : "done"}>Plan</span>
                  <span className={phase === "running" ? "active" : ""}>Evidence</span>
                  <span>Answer</span>
                </div>
              </article>
            </div>
          )}

          {error && (
            <div className="agent-message-row assistant error">
              <span className="message-avatar"><Bot size={17} /></span>
              <article className="agent-message">
                <span className="message-author">Analysis interrupted</span>
                <ErrorMessage message={error} />
              </article>
            </div>
          )}
          <div ref={endRef} />
        </div>

        <AgentQuestionBox />
      </section>

      <RightAgentPanel />
    </div>
  );
}

function AgentWelcome({ onPrompt, processName }: { onPrompt: (prompt: string) => void; processName?: string | null }) {
  const prompts = [
    ["Find delays", "What are the main bottlenecks?"],
    ["Inspect rework", "Where does rework appear?"],
    ["Prioritize improvements", "Which steps should we improve first?"],
    ["Explore automation", "What could be safely automated?"],
  ];

  return (
    <div className="agent-welcome">
      <span className="welcome-icon"><Sparkles size={24} /></span>
      <h3>What would you like to understand?</h3>
      <p>{processName || "Ask about flow, delays, rework, cases, policy, or safe next actions."}</p>
      <div className="agent-starter-grid">
        {prompts.map(([label, prompt]) => (
          <button className="agent-starter" key={prompt} onClick={() => onPrompt(prompt)} type="button">
            <strong>{label}</strong>
            <span>{prompt}</span>
            <ArrowUp size={16} />
          </button>
        ))}
      </div>
    </div>
  );
}

function DocumentPanel() {
  const { activeLog } = useWorkbench();
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [status, setStatus] = useState("");

  useEffect(() => {
    if (!activeLog) return;
    void listDocuments(activeLog.log_id).then(setDocuments).catch((error) => setStatus(readUiError(error)));
  }, [activeLog?.log_id]);

  async function add(file: File | undefined) {
    if (!activeLog || !file) return;
    setStatus("Adding document...");
    try {
      await uploadDocument(activeLog.log_id, file);
      setDocuments(await listDocuments(activeLog.log_id));
      setStatus("Available to the policy specialist.");
    } catch (error) {
      setStatus(readUiError(error));
    }
  }

  async function remove(documentId: string) {
    if (!activeLog) return;
    await deleteDocument(activeLog.log_id, documentId);
    setDocuments(await listDocuments(activeLog.log_id));
  }

  return (
    <section className="agent-side-section knowledge-section">
      <header className="agent-side-heading">
        <div><FileText size={17} /><h3>Knowledge</h3></div>
        <label className="side-icon-button" title="Add process document">
          <FilePlus2 size={17} />
          <span className="sr-only">Add document</span>
          <input accept=".md,.txt,.pdf,text/markdown,text/plain,application/pdf" onChange={(event) => void add(event.target.files?.[0])} type="file" />
        </label>
      </header>
      <p className="agent-side-copy">Policies, SOPs, and SLAs. PDF text is extracted once and cached locally; only relevant passages are sent to the agent.</p>
      {documents.length ? (
        <ul className="knowledge-list">
          {documents.map((document) => (
            <li key={document.document_id}>
              <FileText size={15} />
              <span title={document.filename}>{document.filename}</span>
              <button aria-label={`Remove ${document.filename}`} className="text-button" onClick={() => void remove(document.document_id)} type="button">Remove</button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="agent-side-empty">No supporting documents</p>
      )}
      {status && <p className="agent-side-status">{status}</p>}
    </section>
  );
}

function ArtifactsScreen() {
  const { activeRun, artifacts, artifactsStatus, artifactsError, retryArtifacts } = useWorkbench();
  const rows = artifactRows(artifacts);

  return (
    <div className="screen-grid">
      <section className="panel">
        <PageIntro title="Artifacts" description="Open generated run files, traces, and visualization artifacts." />
        <p className="muted">{activeRun ? `Artifacts for run ${activeRun.run_id}` : "Run the agent before opening artifacts."}</p>
      </section>
      {artifactsStatus === "loading" && <section className="panel">Loading artifacts...</section>}
      {artifactsError && <ErrorMessage message={artifactsError} onRetry={retryArtifacts} />}
      <section className="panel table-panel">
        <h3>Run artifacts</h3>
        {rows.length ? (
          <table>
            <thead><tr>{["File", "Kind", "Size", "Created", "Download"].map((column) => <th key={column}>{column}</th>)}</tr></thead>
            <tbody>
              {artifacts.map((artifact, index) => (
                <tr key={artifact.artifact_id}>
                  {rows[index].map((cell, cellIndex) => <td key={`${artifact.artifact_id}-${cellIndex}`}>{cell}</td>)}
                  <td><a href={artifactUrl(artifact.run_id, artifact.artifact_id)}>Open</a></td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="muted">No artifacts available for the active run.</p>
        )}
      </section>
    </div>
  );
}

function RightAgentPanel() {
  const {
    activeLog,
    activeRun,
    phase,
    cases,
    caseFilterContext,
    approval,
    approvalStatus,
    approvalError,
    submitApprovalDecision,
    toolProposal,
    toolProposalStatus,
    toolProposalError,
    submitToolProposalDecision,
    setScreen,
  } = useWorkbench();

  return (
    <aside className="agent-context-panel">
      <header className="agent-context-header">
        <span>CONTEXT</span>
        <h2>Analysis workspace</h2>
      </header>

      <section className="agent-side-section">
        <div className="agent-side-heading">
          <div><Database size={17} /><h3>Dataset</h3></div>
        </div>
        <strong className="dataset-name" title={activeLog?.original_filename}>{activeLog?.original_filename ?? "No log selected"}</strong>
        <div className="context-metrics">
          <div><span>Cases in scope</span><strong>{cases?.filtered_cases.toLocaleString() ?? "..."}</strong></div>
          <div><span>Events</span><strong>{activeLog?.row_count?.toLocaleString() ?? "..."}</strong></div>
        </div>
        <ActiveFilterSummary context={caseFilterContext} />
      </section>

      <DocumentPanel />

      {activeRun && (
        <section className="agent-side-section">
          <div className="agent-side-heading">
            <div>{phase === "queued" || phase === "running" ? <LoaderCircle className="spin" size={17} /> : <CheckCircle2 size={17} />}<h3>Latest analysis</h3></div>
          </div>
          <p className="agent-side-copy">{runStatusLabel(activeRun)}</p>
          <button className="side-link-button" onClick={() => setScreen("artifacts")} type="button">
            <FolderOpen size={16} /> Open run files
          </button>
        </section>
      )}

      {activeRun?.approval_id && (
        <section className="agent-side-section decision-section">
          <h3>Approval needed</h3>
          <p className="agent-side-copy">Approve a simulation only. No production action will run.</p>
          <p>Status: <strong>{approval?.status ?? "pending"}</strong></p>
          {approvalError && <ErrorMessage message={approvalError} />}
          <div className="stacked-actions">
            <button disabled={approvalStatus === "loading"} onClick={() => submitApprovalDecision("approve")} type="button">Approve simulation</button>
            <button className="ghost" disabled={approvalStatus === "loading"} onClick={() => submitApprovalDecision("reject")} type="button">Reject</button>
            <button className="text-button" disabled={approvalStatus === "loading"} onClick={() => submitApprovalDecision("skip")} type="button">Skip for now</button>
          </div>
        </section>
      )}

      {activeRun?.tool_proposal_id && (
        <section className="agent-side-section decision-section">
          <h3>Analysis capability proposed</h3>
          <p className="agent-side-copy">A missing read-only analysis capability needs review.</p>
          <p>Status: <strong>{toolProposal?.status ?? "pending"}</strong></p>
          {toolProposalError && <ErrorMessage message={toolProposalError} />}
          <div className="stacked-actions">
            <button disabled={toolProposalStatus === "loading"} onClick={() => submitToolProposalDecision("approve")} type="button">Approve proposal</button>
            <button className="ghost" disabled={toolProposalStatus === "loading"} onClick={() => submitToolProposalDecision("reject")} type="button">Reject</button>
            <button className="text-button" disabled={toolProposalStatus === "loading"} onClick={() => submitToolProposalDecision("skip")} type="button">Skip for now</button>
          </div>
        </section>
      )}

      <section className="agent-side-section safety-section">
        <div className="agent-side-heading">
          <div><ShieldCheck size={17} /><h3>Simulation-safe</h3></div>
        </div>
        <p className="agent-side-copy">The analyst can inspect data and propose actions. It cannot send emails, update systems, or execute production RPA.</p>
      </section>
    </aside>
  );
}

function PageIntro({ title, description }: { title: string; description: string }) {
  return (
    <div className="page-intro">
      <div>
        <p className="eyebrow">Workspace</p>
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
    </div>
  );
}

function OverviewTabs({ active, onChange }: { active: "map" | "statistics"; onChange: (screen: ScreenId) => void }) {
  return (
    <nav aria-label="Overview sections" className="segmented overview-tabs">
      <button className={active === "map" ? "active" : ""} onClick={() => onChange("map")} type="button">Process</button>
      <button className={active === "statistics" ? "active" : ""} onClick={() => onChange("statistics")} type="button">Measures</button>
    </nav>
  );
}

function Step({ label, done }: { label: string; done: boolean }) {
  return <span className={done ? "step done" : "step"}>{label}</span>;
}

function Timeline({ rows }: { rows: string[][] }) {
  return (
    <ol className="timeline">
      {rows.map(([index, activity, timestamp]) => (
        <li key={`${index}-${activity}-${timestamp}`}>
          <strong>{activity}</strong>
          <span>{timestamp}</span>
        </li>
      ))}
    </ol>
  );
}

function CaseFilterGroups({
  filters,
  selected,
  onSelect,
}: {
  filters: CaseFilterOption[];
  selected: string;
  onSelect: (key: string) => Promise<void>;
}) {
  const selectedFilter = filters.find((filter) => filter.key === selected);
  const [tooltip, setTooltip] = useState<{ filter: CaseFilterOption; x: number; y: number } | null>(null);
  const groups = filters.reduce<Record<string, CaseFilterOption[]>>((result, filter) => {
    (result[filter.group] ??= []).push(filter);
    return result;
  }, {});

  function showTooltip(event: MouseEvent<HTMLElement> | FocusEvent<HTMLElement>, filter: CaseFilterOption) {
    const rect = event.currentTarget.getBoundingClientRect();
    setTooltip({
      filter,
      x: Math.min(rect.right + 14, window.innerWidth - 380),
      y: Math.max(16, rect.top - 8),
    });
  }

  return (
    <div className="case-filter-groups" onMouseLeave={() => setTooltip(null)}>
      {Object.entries(groups).map(([group, options]) => (
        <section key={group}>
          <h4>{group}</h4>
          <div className="case-filter-chips">
            {options.map((option) => (
              <button
                className={option.key === selected ? "active" : "ghost"}
                disabled={option.case_count === 0}
                key={option.key}
                onClick={() => void onSelect(option.key)}
                onMouseEnter={(event) => showTooltip(event, option)}
                onFocus={(event) => showTooltip(event, option)}
                onBlur={() => setTooltip(null)}
                type="button"
              >
                {option.label} <span>{option.case_count}</span>
                <span className="case-filter-help" aria-label={`${option.label} filter rule`} tabIndex={0}>
                  ?
                </span>
              </button>
            ))}
          </div>
        </section>
      ))}
      {tooltip && (
        <div
          className="case-filter-tooltip"
          role="tooltip"
          style={{ left: tooltip.x, top: tooltip.y }}
        >
          <strong>{tooltip.filter.label}</strong>
          <span>{tooltip.filter.description}</span>
          {tooltip.filter.reference && <em>{tooltip.filter.reference}</em>}
        </div>
      )}
    </div>
  );
}

function AgentQuestionBox() {
  const { askAgent, phase, activeLog } = useWorkbench();
  const [text, setText] = useState("");
  const running = phase === "queued" || phase === "running";

  function submit() {
    const question = text.trim();
    if (!question || running || !activeLog) return;
    askAgent(question);
    setText("");
  }

  return (
    <form className="agent-composer" onSubmit={(event) => { event.preventDefault(); submit(); }}>
      <textarea
        aria-label="Ask the process analyst"
        disabled={!activeLog}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            submit();
          }
        }}
        placeholder="Ask about bottlenecks, rework, cases, policy, or improvement opportunities..."
        rows={1}
        value={text}
      />
      <div className="composer-footer">
        <span>{activeLog ? "Uses this log, active filters, and connected process documents" : "Select an event log to begin"}</span>
        <button aria-label="Send question" className="send-button" disabled={!activeLog || running || !text.trim()} title="Send question" type="submit">
          {running ? <LoaderCircle className="spin" size={19} /> : <ArrowUp size={19} />}
        </button>
      </div>
    </form>
  );
}

function MetricToggle({
  metric,
  active,
  onSelect,
}: {
  metric: ProcessMapMetric;
  active: ProcessMapMetric;
  onSelect: (metric: ProcessMapMetric) => void;
}) {
  return (
    <button
      aria-pressed={metric === active}
      className={metric === active ? "active" : "ghost"}
      onClick={() => onSelect(metric)}
      type="button"
    >
      {metric === "frequency" ? "Frequency" : "Performance"}
    </button>
  );
}

function Metric({ label, value, className = "" }: { label: string; value: string; className?: string }) {
  return <div className={`metric ${className}`}><span>{label}</span><strong>{value}</strong></div>;
}

function LoadingMetric({ label }: { label: string }) {
  return (
    <div className="metric loading-metric">
      <span>{label}</span>
      <strong>Loading</strong>
    </div>
  );
}

function LoadingPanel({ title, text }: { title: string; text: string }) {
  return (
    <div className="inline-loading-panel" role="status" aria-live="polite">
      <span className="loading-spinner small" aria-hidden="true" />
      <div>
        <strong>{title}</strong>
        <span>{text}</span>
      </div>
    </div>
  );
}

function MapLoadingOverlay({ label }: { label: string }) {
  return (
    <div className="map-loading-overlay" role="status" aria-live="polite">
      <span className="loading-spinner" aria-hidden="true" />
      <strong>{label}</strong>
      <span>Calculating nodes, paths, and transition metrics.</span>
    </div>
  );
}

function ProcessActivityNode({ data }: NodeProps<WorkbenchFlowNode>) {
  return (
    <div className="process-node">
      <Handle type="target" position={Position.Top} isConnectable={false} />
      <strong>{data.label}</strong>
      <div className="process-tooltip">
        <strong>Activity Info</strong>
        <strong>{data.label}</strong>
        <span><b>Events</b>{data.count.toLocaleString()}</span>
        <span><b>Cases</b>{data.caseCount.toLocaleString()}</span>
        {data.isStart && <em>Start activity</em>}
        {data.isEnd && <em>End activity</em>}
      </div>
      <Handle type="source" position={Position.Bottom} isConnectable={false} />
    </div>
  );
}

function ProcessTerminalNode({ data }: NodeProps<WorkbenchFlowNode>) {
  return (
    <div className={data.kind === "start" ? "terminal-node start" : "terminal-node end"}>
      {data.kind === "end" && <Handle type="target" position={Position.Top} isConnectable={false} />}
      <span>{data.label}</span>
      {data.kind === "start" && <Handle type="source" position={Position.Bottom} isConnectable={false} />}
    </div>
  );
}

function ProcessEdge({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  style,
  markerEnd,
  label,
  data,
}: EdgeProps) {
  const [hovered, setHovered] = useState(false);
  const [edgePath, labelX, labelY] = getSmoothStepPath({
    sourceX,
    sourceY,
    sourcePosition,
    targetX,
    targetY,
    targetPosition,
    borderRadius: 12,
  });
  const edgeData = data as WorkbenchMapEdgeData | undefined;
  const labelText = typeof label === "string" || typeof label === "number" ? String(label) : "";

  return (
    <>
      <g
        className={hovered ? "process-edge is-hovered" : "process-edge"}
        onMouseEnter={() => setHovered(true)}
        onMouseLeave={() => setHovered(false)}
      >
        <BaseEdge
          id={id}
          markerEnd={markerEnd}
          path={edgePath}
          style={{
            ...style,
            strokeWidth: hovered ? Math.max(Number(style?.strokeWidth ?? 2), 5) : style?.strokeWidth,
          }}
        />
        <path className="process-edge-hit" d={edgePath} />
      </g>
      <EdgeLabelRenderer>
        <div
          className={hovered ? "process-edge-label is-hovered" : "process-edge-label"}
          style={{ transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)` }}
          onMouseEnter={() => setHovered(true)}
          onMouseLeave={() => setHovered(false)}
        >
          {labelText}
          {edgeData && (
            <div className="process-edge-tooltip">
              <strong>Transition</strong>
              <span><b>From</b>{edgeData.sourceLabel}</span>
              <span><b>To</b>{edgeData.targetLabel}</span>
              <span><b>Events</b>{edgeData.count.toLocaleString()}</span>
              <span><b>Cases</b>{edgeData.caseCount.toLocaleString()}</span>
              <span><b>Avg waiting</b>{edgeData.avgWaitingLabel}</span>
              <span><b>Median waiting</b>{edgeData.medianWaitingLabel}</span>
            </div>
          )}
        </div>
      </EdgeLabelRenderer>
    </>
  );
}

const emptyMapping: LogColumnMapping = {
  case_id_column: null,
  activity_column: null,
  timestamp_column: null,
  resource_column: null,
};

function MappingSelect({
  columns,
  label,
  onChange,
  required = false,
  value,
}: {
  columns: string[];
  label: string;
  onChange: (value: string) => void;
  required?: boolean;
  value: string | null;
}) {
  return (
    <label className="mapping-field">
      <span>{label}{required ? " *" : ""}</span>
      <select onChange={(event) => onChange(event.target.value)} value={value ?? ""}>
        <option value="">Select column</option>
        {columns.map((column) => (
          <option key={column} value={column}>{column}</option>
        ))}
      </select>
    </label>
  );
}

function PreviewTable({ columns, rows }: { columns: string[]; rows: Array<Record<string, unknown>> }) {
  return (
    <section className="panel table-panel preview-panel">
      <div className="table-heading">
        <h3>Log preview</h3>
        <span className="muted">First {rows.length} rows</span>
      </div>
      <div className="preview-table-wrap">
        <table>
          <thead><tr>{columns.map((column) => <th key={column}>{column}</th>)}</tr></thead>
          <tbody>
            {rows.map((row, rowIndex) => (
              <tr key={rowIndex}>
                {columns.map((column) => (
                  <td key={`${rowIndex}-${column}`}>{String(row[column] ?? "")}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Table({ title, columns, rows }: { title: string; columns: string[]; rows: string[][] }) {
  return (
    <section className="panel table-panel">
      {title && <h3>{title}</h3>}
      {rows.length ? (
        <table>
          <thead><tr>{columns.map((column) => <th key={column}>{column}</th>)}</tr></thead>
          <tbody>
            {rows.map((row, rowIndex) => (
              <tr key={rowIndex}>{row.map((cell, cellIndex) => <td key={`${rowIndex}-${cellIndex}`}>{cell}</td>)}</tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="muted">No data available.</p>
      )}
    </section>
  );
}

function Collapsible({ title, children, open = false }: { title: string; children: ReactNode; open?: boolean }) {
  return (
    <details className="collapsible-panel" open={open}>
      <summary>{title}</summary>
      {children}
    </details>
  );
}

function TransitionList({ rows }: { rows: string[][] }) {
  return (
    <section className="transition-list">
      <h3>Top transitions</h3>
      {rows.length ? rows.map(([from, to, count, avgWaiting]) => (
        <article className="transition-card" key={`${from}-${to}`}>
          <div className="transition-path">
            <span title={from}>{from}</span>
            <strong>{"\u2192"}</strong>
            <span title={to}>{to}</span>
          </div>
          <div className="transition-meta">
            <span>{count}</span>
            <span>{avgWaiting}</span>
          </div>
        </article>
      )) : <p className="muted">No transitions available.</p>}
    </section>
  );
}

function VariantTable({ variants, limit = 5 }: { variants: VariantListResponse; limit?: number }) {
  const rows = variantsForCoverage(variants.variants, 80);
  const visibleRows = rows.slice(0, limit);
  const covered = rows.reduce((sum, row) => sum + row.percentage, 0);

  return (
    <section className="panel table-panel variants-panel">
      <div className="table-heading">
        <h3>Variants covering {Math.min(covered, 100).toFixed(1)}%</h3>
        <span className="muted">{visibleRows.length} of {variants.total_variants.toLocaleString()} variants shown</span>
      </div>
      <table className="variants-table">
        <thead><tr><th>ID</th><th>Sequence</th><th>Cases</th><th>Share</th><th>Avg</th></tr></thead>
        <tbody>
          {visibleRows.map((variant) => (
            <tr key={variant.variant_id}>
              <td className="nowrap">{shortVariantId(variant.variant_id)}</td>
              <td><VariantSequence steps={variant.activity_sequence} /></td>
              <td className="numeric">{variant.case_count.toLocaleString()}</td>
              <td className="numeric">{variant.percentage.toFixed(1)}%</td>
              <td className="numeric">{formatVariantDuration(variant.average_duration_seconds)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function VariantComparisonPanel({
  logId,
  variants,
}: {
  logId: string | null;
  variants: VariantListResponse | null;
}) {
  const options = variants?.variants ?? [];
  const [left, setLeft] = useState("");
  const [right, setRight] = useState("");
  const [comparison, setComparison] = useState<VariantComparisonResponse | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setLeft(options[0]?.activity_sequence.join(" -> ") ?? "");
    setRight(options[1]?.activity_sequence.join(" -> ") ?? "");
    setComparison(null);
  }, [variants?.log_id, options.length]);

  async function runComparison() {
    if (!logId || !left || !right || left === right) return;
    setLoading(true);
    setError("");
    try {
      setComparison(await compareVariants(logId, left, right));
    } catch (nextError) {
      setError(nextError instanceof Error ? nextError.message : "Could not compare variants.");
    } finally {
      setLoading(false);
    }
  }

  if (options.length < 2) {
    return <p className="muted">At least two execution paths are required for comparison.</p>;
  }

  return (
    <div className="variant-comparison">
      <p className="muted">Select two common paths. The comparison uses complete cases from the uploaded log.</p>
      <div className="variant-compare-selectors">
        <label>Variant A<select value={left} onChange={(event) => setLeft(event.target.value)}>{options.map((item) => { const value = item.activity_sequence.join(" -> "); return <option key={item.variant_id} value={value}>{shortVariant(value)} ({item.case_count})</option>; })}</select></label>
        <label>Variant B<select value={right} onChange={(event) => setRight(event.target.value)}>{options.map((item) => { const value = item.activity_sequence.join(" -> "); return <option key={item.variant_id} value={value}>{shortVariant(value)} ({item.case_count})</option>; })}</select></label>
        <button className="primary-button" disabled={loading || left === right} onClick={() => void runComparison()} type="button">{loading ? "Comparing..." : "Compare"}</button>
      </div>
      {left === right && <p className="filter-validation">Choose two different variants.</p>}
      {error && <ErrorMessage message={error} />}
      {comparison && (
        <div className="variant-comparison-results">
          <VariantComparisonCard label="Variant A" side={comparison.left} unique={comparison.left_only_activities} />
          <VariantComparisonCard label="Variant B" side={comparison.right} unique={comparison.right_only_activities} />
          <div className="variant-difference-summary">
            <strong>Key differences</strong>
            <span>{comparison.common_activities.length} shared activities</span>
            <span>{comparison.left_only_transitions.length} transitions only in A</span>
            <span>{comparison.right_only_transitions.length} transitions only in B</span>
            <span>Average duration difference: {comparison.average_duration_difference_seconds == null ? "Not available" : formatSeconds(Math.abs(comparison.average_duration_difference_seconds))}</span>
          </div>
        </div>
      )}
    </div>
  );
}

function VariantComparisonCard({
  label,
  side,
  unique,
}: {
  label: string;
  side: VariantComparisonResponse["left"];
  unique: string[];
}) {
  return (
    <article className="variant-comparison-card">
      <span>{label}</span>
      <strong>{side.case_count.toLocaleString()} cases 쨌 {side.percentage.toFixed(1)}%</strong>
      <p>Average duration: {formatSeconds(side.average_duration_seconds)}</p>
      <div className="variant-path-preview">{side.activity_sequence.map((activity, index) => <span key={`${activity}-${index}`}>{activity}</span>)}</div>
      <p className="muted">Unique activities: {unique.length ? unique.join(", ") : "None"}</p>
    </article>
  );
}

function VariantSequence({ steps }: { steps: string[] }) {
  const visible = steps.length > 6
    ? [...steps.slice(0, 3), `+${steps.length - 5} more`, ...steps.slice(-2)]
    : steps;
  return (
    <div className="variant-sequence">
      {visible.map((step, index) => (
        <span className={step.includes(" more") ? "variant-chip muted-chip" : "variant-chip"} key={`${step}-${index}`}>
          {step}
        </span>
      ))}
    </div>
  );
}

function variantsForCoverage(variants: VariantSummary[], targetPercent: number): VariantSummary[] {
  let covered = 0;
  const rows: VariantSummary[] = [];
  for (const variant of variants) {
    if (covered >= targetPercent) break;
    rows.push(variant);
    covered += variant.percentage;
  }
  return rows;
}

function shortVariantId(id: string): string {
  return id.replace(/^variant_?/, "V");
}

function formatVariantDuration(seconds: number | null): string {
  if (seconds == null) return "-";
  if (seconds < 3600) return `${Math.round(seconds / 60)}m`;
  return `${(seconds / 3600).toFixed(1)}h`;
}

function formatShortDateTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function fourWordContext(log: LogUploadResponse): string {
  const summary = log.process_context?.summary?.replace(/^agent estimate:\s*/i, "").trim();
  if (!summary || !hasUsefulContext(log)) return "Context not inferred";
  return summary.split(/\s+/).slice(0, 4).join(" ");
}

function hasUsefulContext(log: LogUploadResponse): boolean {
  const summary = log.process_context?.summary?.toLowerCase().trim() ?? "";
  return Boolean(summary)
    && !summary.startsWith("this appears to be")
    && !summary.startsWith("process context has not")
    && summary !== "context not inferred";
}

function JsonDetails({ title, value }: { title: string; value: unknown }) {
  return (
    <details className="json-details">
      <summary>{title}</summary>
      <pre>{JSON.stringify(value, null, 2)}</pre>
    </details>
  );
}

function ErrorMessage({ message, onRetry }: { message: string; onRetry?: () => void | Promise<void> }) {
  return (
    <section className="panel error-panel" role="alert">
      <h3>Request failed</h3>
      <p>{message}</p>
      {onRetry && <button className="ghost" onClick={() => void onRetry()} type="button">Retry</button>}
    </section>
  );
}

function readUiError(error: unknown): string {
  if (error instanceof Error) return error.message;
  return "Request failed.";
}

function roleForUploadColumn(
  column: string,
  log: LogUploadResponse,
  mapping: LogColumnMapping,
): string {
  if (column === mapping.case_id_column) return "Case ID";
  if (column === mapping.activity_column) return "Activity";
  if (column === mapping.timestamp_column) return "Timestamp";
  if (column === mapping.resource_column) return "Resource";
  if (column === log.detected_case_column) return "Case ID";
  if (column === log.detected_activity_column) return "Activity";
  if (column === log.detected_timestamp_column) return "Timestamp";
  if (column === log.detected_resource_column) return "Resource";
  return "Attribute";
}
