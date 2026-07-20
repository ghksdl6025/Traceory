import { useEffect, useRef, useState, type DragEvent, type FocusEvent, type MouseEvent, type ReactNode } from "react";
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
import "@xyflow/react/dist/style.css";
import { artifactUrl } from "../api/artifacts";
import { getHealth, type HealthResponse } from "../api/health";
import { getAppSettings, updateAppSettings, type AppSettings } from "../api/settings";
import { artifactRows } from "../adapters/artifactAdapter";
import { adaptProcessMap, type WorkbenchFlowNode, type WorkbenchMapEdgeData } from "../adapters/processMapAdapter";
import { adaptProfile, formatSeconds } from "../adapters/profileAdapter";
import { runStatusLabel } from "../adapters/runAdapter";
import type {
  CaseFilterOption,
  LogColumnMapping,
  LogUploadResponse,
  ProcessMapMetric,
  VariantListResponse,
  VariantSummary,
} from "../types/api";
import { useWorkbench } from "./WorkbenchProvider";
import { type ScreenId } from "./mockData";

const screens: Array<[ScreenId, string]> = [
  ["import", "Import"],
  ["logs", "Logs"],
  ["map", "Map"],
  ["statistics", "Statistics"],
  ["cases", "Cases"],
  ["agent", "Agent"],
  ["actions", "Actions"],
  ["artifacts", "Artifacts"],
  ["settings", "Settings"],
];

const nodeTypes = {
  processActivity: ProcessActivityNode,
  processTerminal: ProcessTerminalNode,
};

const edgeTypes = {
  processEdge: ProcessEdge,
};

export function WorkbenchApp() {
  const { screen, setScreen, imported, phase, activeLog, activeRun } = useWorkbench();
  const screenLabel = screens.find(([id]) => id === screen)?.[1] ?? "Workbench";
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState(false);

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
        <div className="brand-mark">AP</div>
        {screens.map(([id, label]) => (
          <button
            className={screen === id ? "nav-item active" : "nav-item"}
            disabled={!imported && id !== "import" && id !== "logs" && id !== "settings"}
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
            <p>{activeLog?.original_filename ?? "Upload a CSV event log to begin"}</p>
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
            {activeRun?.approval_id && <span className="pill warning">Approval pending</span>}
            <button className="ghost icon-button" onClick={() => setScreen("settings")} type="button" aria-label="Settings">⚙ Settings</button>
          </div>
        </header>

        <main className="workbench-content">
          {screen === "import" && <ImportScreen />}
          {screen === "logs" && <LogsScreen />}
          {screen === "map" && <MapScreen />}
          {screen === "statistics" && <StatisticsScreen />}
          {screen === "cases" && <CasesScreen />}
          {screen === "agent" && <AgentScreen />}
          {screen === "actions" && <ActionsScreen />}
          {screen === "artifacts" && <ArtifactsScreen />}
          {screen === "settings" && <SettingsScreen onSaved={refreshHealth} />}
        </main>
      </div>
    </div>
  );
}

function SettingsScreen({ onSaved }: { onSaved: () => Promise<void> }) {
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
    uploadCsv,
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
    await uploadCsv(file);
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
        <h2>Upload a CSV event log</h2>
        <p>Start with a local event log. The backend profiles the CSV and prepares the process map, cases, and variants.</p>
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
            <h3>Select event log</h3>
            <label
              className="drop-target"
              onDragOver={(event) => event.preventDefault()}
              onDrop={acceptDroppedFile}
            >
              <strong>{file ? file.name : "Choose a CSV file"}</strong>
              <span>Drop a CSV here or open the file picker</span>
              <input
                accept=".csv,text/csv"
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
              <p className="muted">Upload or open a CSV to see detected columns and preview rows.</p>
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
                    Before the app builds a process map, confirm which CSV columns mean case, activity, and time.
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

  return (
    <section className="screen-grid">
      <section className="panel">
        <div className="table-heading">
          <PageIntro title="Saved logs" description="Open an uploaded log without uploading it again." />
          <button className="ghost" onClick={() => void loadRecentLogs()} type="button">Refresh</button>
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
            <span>{fourWordContext(group.contextLog)}</span>
            <small>{formatShortDateTime(group.latest.created_at)}</small>
            <span className="muted">{group.latest.row_count ?? "Unknown"} rows / {group.latest.columns.length} columns</span>
            <div className="button-row">
              <button onClick={() => void openUploadedLog(group.latest.log_id)} type="button">Open latest</button>
              <button className="ghost recent-log-delete" onClick={() => void deleteGroup(group)} type="button">Delete</button>
            </div>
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
  contextLog: LogUploadResponse;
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
        contextLog: sorted.find((log) => hasUsefulContext(log)) ?? sorted[0],
        logs: sorted,
      };
    })
    .sort((a, b) => b.latest.created_at.localeCompare(a.latest.created_at));
}

function MapScreen() {
  const {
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
  const uiMap = adaptProcessMap(processMap, processMapMetric, topVariantPaths, variants);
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
        <PageIntro title="Process map" description="Explore the process flow and switch between frequency and performance views." />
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
                  ✎ Edit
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
          <span className="muted">{processMap?.discovery_algorithm ?? "No discovery result"}</span>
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
  const { activeLog, profile, profileStatus, profileError, retryProfile, variants, variantsStatus, variantsError, retryVariants } = useWorkbench();
  const uiProfile = adaptProfile(profile, activeLog);
  const calculatedKpis = profile?.domain_kpis ?? [];

  if (profileStatus === "loading") return <section className="panel">Loading statistics...</section>;
  if (profileError) return <ErrorMessage message={profileError} onRetry={retryProfile} />;
  if (!uiProfile) return <section className="panel">Upload a CSV log to view statistics.</section>;

  return (
    <div className="screen-grid">
      <PageIntro title="Statistics" description="Read the log-level KPIs, variants, and likely bottleneck candidates." />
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
          <h3>★ Agent-suggested domain KPIs</h3>
          <p className="muted">Calculated when the current event log has enough matching evidence. Hover a card to see the calculation reference.</p>
          <div className="domain-kpi-grid">
            {calculatedKpis.map((kpi) => (
              <article className="domain-kpi-card" key={kpi.label}>
                <span>★ {kpi.label}</span>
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
    setCaseFilter,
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
  const uiMap = adaptProcessMap(processMap, processMapMetric, selectedVisiblePaths, null);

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
        </div>
        {casesStatus === "loading" && <p className="muted">Loading cases...</p>}
        {casesError && <ErrorMessage message={casesError} />}
        <section className="case-filter-summary">
          <h3>{selectedFilter?.label ?? "All cases"}</h3>
          <strong>{(cases?.filtered_cases ?? 0).toLocaleString()}</strong>
          <p className="muted">matching cases from {(cases?.total_cases ?? 0).toLocaleString()} total cases</p>
          {selectedFilter && <p>{selectedFilter.description}</p>}
        </section>
      </section>
      <section className="panel case-detail">
        <div className="page-toolbar">
          <div>
            <h3>{selectedFilter?.label ?? "All cases"} process map</h3>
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
              key={`${processMap?.selected_filter_key ?? "all"}-${processMapMetric}-${selectedVisiblePaths}-${uiMap.nodes.length}-${uiMap.flowEdges.length}`}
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

function AgentScreen() {
  const {
    phase,
    activeLog,
    activeRun,
    runtimeStatus,
    runtimeError,
    pollingError,
    conversation,
  } = useWorkbench();
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [conversation.length, phase]);

  return (
    <div className="agent-layout">
      <section className="center-panel">
        <PageIntro title="Agent analysis" description="Ask plain-language questions about this event log." />
        <AgentQuestionBox />
        <section className="panel agent-status-card">
          <h2>Current analysis</h2>
          <div className="execution-steps">
            <Step label="Question received" done={conversation.length > 0} />
            <Step label="Evidence checked" done={phase === "running" || phase === "completed"} />
            <Step label="Answer ready" done={phase === "completed"} />
          </div>
          {activeRun && <p className="muted">{runStatusLabel(activeRun)}</p>}
          {runtimeStatus === "loading" && <p className="muted">Submitting runtime query...</p>}
          {runtimeError && <ErrorMessage message={runtimeError} />}
          {pollingError && <ErrorMessage message={pollingError} />}
          {activeRun?.error && <ErrorMessage message={activeRun.error.message} />}
        </section>
        <section className="panel conversation-panel">
          <h2>Conversation</h2>
          {conversation.length ? (
            <div className="chat-thread">
              {conversation.map((message, index) => (
                <article className={`chat-message ${message.role}`} key={`${message.role}-${index}-${message.runId ?? ""}`}>
                  <span>{message.role === "user" ? "You" : "Agent"}</span>
                  <p>{message.text}</p>
                  {message.status && <em>{message.status}</em>}
                </article>
              ))}
              <div ref={endRef} />
            </div>
          ) : (
            <p className="muted">{activeLog ? "Ask a question to start the analysis." : "Upload a log before asking the agent."}</p>
          )}
        </section>
        <section className="panel">
          <h2>How the agent works</h2>
          <p className="muted">The backend first collects process evidence from MCP tools, then specialist agents interpret the evidence, and the supervisor produces the final answer.</p>
        </section>
      </section>
      <RightAgentPanel showQuestionBox={false} />
    </div>
  );
}

function ActionsScreen() {
  const {
    activeRun,
    approval,
    approvalStatus,
    approvalError,
    submitApprovalDecision,
    toolProposal,
    toolProposalStatus,
    toolProposalError,
    submitToolProposalDecision,
  } = useWorkbench();
  const approvalLoading = approvalStatus === "loading";
  const proposalLoading = toolProposalStatus === "loading";

  return (
    <div className="screen-grid">
      <section className="panel">
        <PageIntro title="Actions" description="Review approval and tool proposal decisions for the active run." />
        <p className="muted">This app only simulates approved actions. It does not send emails, update ERP systems, write databases, or trigger production RPA.</p>
      </section>
      {activeRun?.approval_id ? (
        <section className="panel action-card">
          <h3>Approval {activeRun.approval_id}</h3>
          <p>Status: {approval?.status ?? activeRun.lifecycle_status}</p>
          {approval?.approval && <JsonDetails title="Approval details" value={approval.approval} />}
          {approval?.action_execution_result && <JsonDetails title="Simulation result" value={approval.action_execution_result} />}
          {approvalError && <ErrorMessage message={approvalError} />}
          <div className="button-row">
            <button disabled={approvalLoading} onClick={() => submitApprovalDecision("approve")} type="button">Approve simulation</button>
            <button className="ghost" disabled={approvalLoading} onClick={() => submitApprovalDecision("reject")} type="button">Reject</button>
            <button className="ghost" disabled={approvalLoading} onClick={() => submitApprovalDecision("skip")} type="button">Skip</button>
          </div>
        </section>
      ) : (
        <section className="panel"><p className="muted">No pending approval for the active run.</p></section>
      )}
      {activeRun?.tool_proposal_id && (
        <section className="panel action-card">
          <h3>Tool proposal {activeRun.tool_proposal_id}</h3>
          <p>Status: {toolProposal?.status ?? "pending"}</p>
          {toolProposal?.proposal && <JsonDetails title="Proposal details" value={toolProposal.proposal} />}
          {toolProposalError && <ErrorMessage message={toolProposalError} />}
          <div className="button-row">
            <button disabled={proposalLoading} onClick={() => submitToolProposalDecision("approve")} type="button">Approve</button>
            <button className="ghost" disabled={proposalLoading} onClick={() => submitToolProposalDecision("reject")} type="button">Reject</button>
            <button className="ghost" disabled={proposalLoading} onClick={() => submitToolProposalDecision("skip")} type="button">Skip</button>
          </div>
        </section>
      )}
    </div>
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

function RightAgentPanel({ showQuestionBox = true }: { showQuestionBox?: boolean }) {
  const {
    activeRun,
    approval,
    approvalStatus,
    approvalError,
    submitApprovalDecision,
    toolProposal,
    toolProposalStatus,
    toolProposalError,
    submitToolProposalDecision,
  } = useWorkbench();

  return (
    <aside className="right-panel">
      {showQuestionBox && <AgentQuestionBox />}
      <section className="panel">
        <h3>Safety boundary</h3>
        <p className="muted">Approved actions are simulation-only. No emails, ERP writes, database updates, or production RPA triggers.</p>
      </section>
      {activeRun?.approval_id && (
        <section className="panel action-card">
          <h3>Approval needed</h3>
          <p className="muted">Simulation-only decision for {activeRun.approval_id}</p>
          <p>Status: {approval?.status ?? "pending"}</p>
          {approvalError && <ErrorMessage message={approvalError} />}
          <div className="button-row">
            <button disabled={approvalStatus === "loading"} onClick={() => submitApprovalDecision("approve")} type="button">Approve simulation</button>
            <button className="ghost" disabled={approvalStatus === "loading"} onClick={() => submitApprovalDecision("reject")} type="button">Reject</button>
            <button className="ghost" disabled={approvalStatus === "loading"} onClick={() => submitApprovalDecision("skip")} type="button">Skip</button>
          </div>
        </section>
      )}
      {activeRun?.tool_proposal_id && (
        <section className="panel action-card">
          <h3>Tool proposal</h3>
          <p className="muted">The agent proposed a missing read-only analysis capability.</p>
          <p>Status: {toolProposal?.status ?? "pending"}</p>
          {toolProposal?.proposal && <JsonDetails title="Proposal details" value={toolProposal.proposal} />}
          {toolProposalError && <ErrorMessage message={toolProposalError} />}
          <div className="button-row">
            <button disabled={toolProposalStatus === "loading"} onClick={() => submitToolProposalDecision("approve")} type="button">Approve</button>
            <button className="ghost" disabled={toolProposalStatus === "loading"} onClick={() => submitToolProposalDecision("reject")} type="button">Reject</button>
            <button className="ghost" disabled={toolProposalStatus === "loading"} onClick={() => submitToolProposalDecision("skip")} type="button">Skip</button>
          </div>
        </section>
      )}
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
  const [text, setText] = useState("What are the main bottlenecks?");
  const prompts = [
    "What are the main bottlenecks?",
    "Where does rework appear?",
    "Which steps should we improve first?",
    "What could be safely automated?",
  ];

  return (
    <section className="panel">
      <h2>Agent</h2>
      <textarea value={text} onChange={(event) => setText(event.target.value)} />
      <div className="prompt-list">
        {prompts.map((prompt) => (
          <button className="ghost" key={prompt} onClick={() => setText(prompt)} type="button">{prompt}</button>
        ))}
      </div>
      <button disabled={!activeLog || phase === "queued" || phase === "running"} onClick={() => askAgent(text)} type="button">
        {phase === "queued" || phase === "running" ? "Running..." : "Ask agent"}
      </button>
    </section>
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
            <strong>→</strong>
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
