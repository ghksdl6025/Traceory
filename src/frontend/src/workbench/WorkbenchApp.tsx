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
  ChevronDown,
  ChevronUp,
  Database,
  FilePlus2,
  FileText,
  FolderOpen,
  LoaderCircle,
  RotateCcw,
  Save,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { artifactUrl } from "../api/artifacts";
import { getCaseFilterOptions } from "../api/cases";
import { getHealth, type HealthResponse } from "../api/health";
import {
  buildJourney,
  applyJourneyRecipe,
  confirmJourneySteps,
  confirmJourneyRelationship,
  createJourney,
  getJourneyStepSuggestions,
  getJourneyRecipeOptions,
  getProcessDraft,
  getRelationshipSuggestions,
  markJourneyInvestigationReviewed,
  previewJourneySteps,
  saveJourneyRecipe,
  undoJourney,
} from "../api/journeys";
import { getMilestonePreview, uploadLog } from "../api/logs";
import {
  clearRuntimeArtifacts,
  clearStorageCaches,
  checkForUpdate,
  getAppSettings,
  getStorageStatus,
  getUpdateProgress,
  installDownloadedUpdate,
  startUpdateDownload,
  updateAppSettings,
  type AppSettings,
  type StorageAreaStatus,
  type UpdateInfo,
  type UpdateProgress,
} from "../api/settings";
import { compareVariants } from "../api/variants";
import { deleteDocument, listDocuments, uploadDocument, type DocumentRecord } from "../api/documents";
import { artifactRows, formatBytes } from "../adapters/artifactAdapter";
import { adaptProcessMap, type WorkbenchFlowNode, type WorkbenchMapEdgeData } from "../adapters/processMapAdapter";
import { adaptProfile, formatSeconds } from "../adapters/profileAdapter";
import { runStatusLabel } from "../adapters/runAdapter";
import { getAppLocale, localeTag, setAppLocale, tr, type AppLocale } from "../locale";
import type {
  CaseFilterContext,
  CaseFilterMetadataResponse,
  CaseFilterOption,
  LogColumnMapping,
  LogInputDiagnosis,
  LogUploadResponse,
  MilestonePreviewRequest,
  MilestonePreviewResponse,
  ProcessMapMetric,
  JourneyRecord,
  JourneyRecipeCompatibility,
  ProcessDraftResponse,
  JourneyStep,
  JourneyStepPreviewResponse,
  RelationshipSuggestionsResponse,
  VariantListResponse,
  VariantComparisonResponse,
  VariantSummary,
} from "../types/api";
import { OnboardingGuide } from "./OnboardingGuide";
import { useWorkbench } from "./WorkbenchProvider";
import { type ScreenId } from "./workbenchTypes";

const primaryScreens: ScreenId[] = ["import", "map", "agent", "cases"];

function screenName(screen: ScreenId): string {
  const labels: Partial<Record<ScreenId, [string, string]>> = {
    import: ["Import", "Import"],
    map: ["Overview", "Übersicht"],
    statistics: ["Overview", "Übersicht"],
    agent: ["Agent", "Agent"],
    cases: ["Cases", "Fälle"],
    logs: ["History", "Verlauf"],
    settings: ["Settings", "Einstellungen"],
    artifacts: ["Run files", "Analysedateien"],
  };
  const [english, german] = labels[screen] ?? ["Traceory", "Traceory"];
  return tr(english, german);
}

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
  const [locale, setLocale] = useState<AppLocale>(getAppLocale);
  const screenLabel = screenName(screen);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState(false);
  const [updateInfo, setUpdateInfo] = useState<UpdateInfo | null>(null);
  const [updateProgress, setUpdateProgress] = useState<UpdateProgress | null>(null);
  const [showUpdate, setShowUpdate] = useState(false);
  const [showOnboarding, setShowOnboarding] = useState(
    () => window.localStorage.getItem(ONBOARDING_STORAGE_KEY) !== "true",
  );

  function finishOnboarding() {
    window.localStorage.setItem(ONBOARDING_STORAGE_KEY, "true");
    setShowOnboarding(false);
  }

  function changeLocale(nextLocale: AppLocale) {
    setAppLocale(nextLocale);
    setLocale(nextLocale);
  }

  function refreshHealth() {
    return getHealth()
      .then((nextHealth) => {
        setHealth(nextHealth);
        setHealthError(false);
      })
      .catch(() => setHealthError(true));
  }

  async function refreshUpdate(): Promise<UpdateInfo> {
    const nextUpdate = await checkForUpdate();
    setUpdateInfo(nextUpdate);
    return nextUpdate;
  }

  useEffect(() => {
    void refreshHealth();
    refreshUpdate()
      .then((nextUpdate) => {
        if (
          nextUpdate.update_available
          && window.localStorage.getItem("traceory:dismissed-update") !== nextUpdate.latest_version
        ) {
          setShowUpdate(true);
        }
      })
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    if (updateProgress?.status !== "downloading") return;
    const timer = window.setInterval(() => {
      getUpdateProgress()
        .then((progress) => {
          setUpdateProgress(progress);
          if (progress.status === "ready") {
            void installDownloadedUpdate().then(setUpdateProgress).catch((error) => {
              setUpdateProgress({
                status: "failed",
                progress: progress.progress,
                version: progress.version,
                message: readUiError(error),
              });
            });
          }
        })
        .catch(() => undefined);
    }, 500);
    return () => window.clearInterval(timer);
  }, [updateProgress?.status]);

  async function startAutomaticUpdate() {
    try {
      setUpdateProgress(await startUpdateDownload());
    } catch (error) {
      setUpdateProgress({
        status: "failed",
        progress: 0,
        version: updateInfo?.latest_version ?? null,
        message: readUiError(error),
      });
    }
  }

  function dismissUpdate() {
    if (updateInfo) {
      window.localStorage.setItem("traceory:dismissed-update", updateInfo.latest_version);
    }
    setShowUpdate(false);
  }

  return (
    <div className="workbench-shell">
      <aside className="nav-rail">
        <img className="brand-mark" src="/traceory-icon.png" alt="Traceory" title="Traceory" />
        {primaryScreens.map((id) => (
          <button
            className={screen === id || (id === "map" && screen === "statistics") ? "nav-item active" : "nav-item"}
            disabled={!imported && id !== "import"}
            key={id}
            onClick={() => setScreen(id)}
            type="button"
          >
            {screenName(id)}
          </button>
        ))}
      </aside>

      <div className="workbench-main">
        <header className="workbench-header">
          <div>
            <p className="eyebrow">{screenLabel}</p>
            <h1>Agentic Process Analyst</h1>
            <p>{activeLog?.original_filename ?? tr("Upload a CSV or XLSX event log to begin", "Laden Sie zum Start ein CSV- oder XLSX-Event-Log hoch")}</p>
          </div>
          <div className="status-row">
            <StatusPill
              tone={healthError ? "danger" : "success"}
              label={healthError ? tr("System offline", "System offline") : tr("System online", "System online")}
            />
            <StatusPill
              tone={health?.ai_configured ? "success" : "warning"}
              label={health?.ai_configured ? `${tr("AI ready", "KI bereit")}: ${health.ai_model}` : tr("AI key not set", "KI-Schlüssel fehlt")}
            />
            {(phase === "queued" || phase === "running") && (
              <StatusPill tone="info" label={tr("Analyzing", "Analyse läuft")} />
            )}
            {updateInfo?.update_available && (
              <button className="ghost icon-button" onClick={() => setShowUpdate(true)} type="button">
                {tr(`Update ${updateInfo.latest_version}`, `Update ${updateInfo.latest_version}`)}
              </button>
            )}
            {activeRun?.approval_id && <span className="pill warning">{tr("Approval needed", "Freigabe erforderlich")}</span>}
            <label className="language-select">
              <span className="sr-only">{tr("Language", "Sprache")}</span>
              <select aria-label={tr("Language", "Sprache")} onChange={(event) => changeLocale(event.target.value as AppLocale)} value={locale}>
                <option value="en">EN</option>
                <option value="de">DE</option>
              </select>
            </label>
            <button className="ghost icon-button" onClick={() => setScreen("logs")} type="button">{tr("History", "Verlauf")}</button>
            <button className="ghost icon-button" onClick={() => setScreen("settings")} type="button" aria-label={tr("Settings", "Einstellungen")}>{tr("Settings", "Einstellungen")}</button>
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
            <SettingsScreen
              onCheckUpdate={refreshUpdate}
              onOpenUpdate={() => setShowUpdate(true)}
              onSaved={refreshHealth}
              onStartOnboarding={() => setShowOnboarding(true)}
              updateInfo={updateInfo}
            />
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
      {showUpdate && updateInfo && (
        <UpdateDialog
          info={updateInfo}
          onAutomatic={() => void startAutomaticUpdate()}
          onClose={dismissUpdate}
          progress={updateProgress}
        />
      )}
    </div>
  );
}

function UpdateDialog({
  info,
  onAutomatic,
  onClose,
  progress,
}: {
  info: UpdateInfo;
  onAutomatic: () => void;
  onClose: () => void;
  progress: UpdateProgress | null;
}) {
  if (progress && progress.status !== "idle") {
    return (
      <div className="update-screen" role="dialog" aria-modal="true" aria-label={tr("Traceory update", "Traceory-Update")}>
        <img src="/traceory-icon.png" alt="" />
        <h2>{progress.status === "failed" ? tr("Update failed", "Update fehlgeschlagen") : tr("Updating Traceory", "Traceory wird aktualisiert")}</h2>
        <p>{progress.message}</p>
        <progress max="100" value={progress.progress} />
        <strong>{progress.progress}%</strong>
        {(progress.status === "failed" || progress.status === "ready") && (
          <div className="update-actions">
            <a className="button-link" href={info.release_url} rel="noreferrer" target="_blank">
              {tr("Download manually", "Manuell herunterladen")}
            </a>
            <button className="ghost" onClick={onClose} type="button">{tr("Close", "Schließen")}</button>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="onboarding-backdrop">
      <section className="update-dialog" role="dialog" aria-modal="true" aria-labelledby="update-title">
        <div className="update-heading">
          <img src="/traceory-icon.png" alt="" />
          <div>
            <p className="eyebrow">{tr("Update available", "Update verfügbar")}</p>
            <h2 id="update-title">Traceory v{info.latest_version}</h2>
          </div>
        </div>
        <p>{tr("A new version is ready. Would you like to update now?", "Eine neue Version ist verfügbar. Möchten Sie jetzt aktualisieren?")}</p>
        <div className="update-actions">
          <a className="ghost button-link" href={info.release_url} rel="noreferrer" target="_blank">
            {tr("Release notes", "Versionshinweise")}
          </a>
          <span />
          <button onClick={onAutomatic} type="button">{tr("Automatic", "Automatisch")}</button>
          <a className="ghost button-link" href={info.installer_url ?? info.release_url} rel="noreferrer" target="_blank">
            {tr("Manual", "Manuell")}
          </a>
          <button className="ghost" onClick={onClose} type="button">{tr("Not now", "Nicht jetzt")}</button>
        </div>
      </section>
    </div>
  );
}

function SettingsScreen({
  onCheckUpdate,
  onOpenUpdate,
  onSaved,
  onStartOnboarding,
  updateInfo,
}: {
  onCheckUpdate: () => Promise<UpdateInfo>;
  onOpenUpdate: () => void;
  onSaved: () => Promise<void>;
  onStartOnboarding: () => void;
  updateInfo: UpdateInfo | null;
}) {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [apiKey, setApiKey] = useState("");
  const [model, setModel] = useState("gpt-5.5");
  const [status, setStatus] = useState("");
  const [updateStatus, setUpdateStatus] = useState("");

  useEffect(() => {
    getAppSettings().then((next) => {
      setSettings(next);
      setModel(next.openai_model);
    }).catch((error) => setStatus(readUiError(error)));
  }, []);

  async function saveSettings() {
    setStatus(tr("Saving...", "Wird gespeichert..."));
    try {
      const next = await updateAppSettings({
        openai_api_key: apiKey || undefined,
        openai_model: model,
      });
      setSettings(next);
      setModel(next.openai_model);
      setApiKey("");
      await onSaved();
      setStatus(tr("Settings saved.", "Einstellungen gespeichert."));
    } catch (error) {
      setStatus(readUiError(error));
    }
  }

  async function clearKey() {
    setStatus(tr("Clearing key...", "Schlüssel wird gelöscht..."));
    try {
      const next = await updateAppSettings({ clear_openai_api_key: true, openai_model: model });
      setSettings(next);
      await onSaved();
      setStatus(tr("API key cleared.", "API-Schlüssel gelöscht."));
    } catch (error) {
      setStatus(readUiError(error));
    }
  }

  async function checkUpdates() {
    setUpdateStatus(tr("Checking for updates...", "Nach Updates wird gesucht..."));
    try {
      const info = await onCheckUpdate();
      setUpdateStatus(
        info.update_available
          ? tr(`Version ${info.latest_version} is available.`, `Version ${info.latest_version} ist verfügbar.`)
          : tr("Traceory is up to date.", "Traceory ist auf dem neuesten Stand."),
      );
    } catch (error) {
      setUpdateStatus(readUiError(error));
    }
  }

  return (
    <section className="settings-layout">
      <PageIntro title={tr("Settings", "Einstellungen")} description={tr("Configure the AI provider used for web evidence and agent follow-up.", "Konfigurieren Sie den KI-Anbieter für Webquellen und Agentenantworten.")} />
      <section className="panel settings-card settings-primary">
        <h3>{tr("AI provider", "KI-Anbieter")}</h3>
        <p className="muted">
          {tr("API keys are stored locally with Windows DPAPI encryption. The key is never shown after saving.", "API-Schlüssel werden lokal mit Windows DPAPI verschlüsselt. Nach dem Speichern wird der Schlüssel nicht mehr angezeigt.")}
        </p>
        <label>
          {tr("OpenAI API key", "OpenAI API-Schlüssel")}
          <input
            autoComplete="off"
            onChange={(event) => setApiKey(event.target.value)}
            placeholder={settings?.openai_api_key_configured ? tr("Key is saved. Enter a new key to replace it.", "Schlüssel gespeichert. Zum Ersetzen neuen Schlüssel eingeben.") : "sk-..."}
            type="password"
            value={apiKey}
          />
        </label>
        <label>
          {tr("Model", "Modell")}
          <select onChange={(event) => setModel(event.target.value)} value={model}>
            {(settings?.openai_model_choices ?? [model]).map((choice) => (
              <option key={choice} value={choice}>{choice}</option>
            ))}
          </select>
        </label>
        <div className="button-row">
          <button onClick={saveSettings} type="button">{tr("Save settings", "Einstellungen speichern")}</button>
          <button className="ghost" disabled={!settings?.openai_api_key_configured} onClick={clearKey} type="button">{tr("Clear API key", "API-Schlüssel löschen")}</button>
        </div>
        <div className="settings-summary">
          <Metric label={tr("API key", "API-Schlüssel")} value={settings?.openai_api_key_configured ? tr("Configured", "Konfiguriert") : tr("Not set", "Nicht gesetzt")} />
          <Metric label={tr("Encryption", "Verschlüsselung")} value={settings?.encryption ?? "windows_dpapi"} />
          <Metric label={tr("Model", "Modell")} value={settings?.openai_model ?? model} />
        </div>
        {status && <p className="muted">{status}</p>}
      </section>
      <section className="panel settings-card settings-update">
        <h3>{tr("App updates", "App-Updates")}</h3>
        <div className="version-row">
          <Metric label={tr("Installed", "Installiert")} value={`v${settings?.app_version ?? "..."}`} />
          <Metric
            label={tr("Latest", "Neueste Version")}
            value={updateInfo ? `v${updateInfo.latest_version}` : tr("Not checked", "Nicht geprüft")}
          />
        </div>
        <div className="button-row">
          <button className="ghost" onClick={() => void checkUpdates()} type="button">{tr("Check for updates", "Nach Updates suchen")}</button>
          {updateInfo?.update_available && (
            <button onClick={onOpenUpdate} type="button">{tr("Update now", "Jetzt aktualisieren")}</button>
          )}
        </div>
        {updateStatus && <p className="settings-message">{updateStatus}</p>}
      </section>
      <section className="panel settings-card settings-help">
        <h3>{tr("Help & onboarding", "Hilfe & Einführung")}</h3>
        <p className="muted">{tr("Review the short guide to importing a log and using optional AI features.", "Öffnen Sie die Kurzanleitung zum Log-Import und zu optionalen KI-Funktionen.")}</p>
        <button className="ghost" onClick={onStartOnboarding} type="button">{tr("Replay guide", "Anleitung erneut anzeigen")}</button>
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
    setStatus(tr("Clearing caches...", "Caches werden gelöscht..."));
    await clearStorageCaches();
    await refresh();
    setStatus(tr("Caches cleared.", "Caches gelöscht."));
  }

  async function clearRuntime() {
    setStatus(tr("Clearing runtime artifacts...", "Analysedateien werden gelöscht..."));
    await clearRuntimeArtifacts();
    await refresh();
    setStatus(tr("Runtime artifacts cleared. Uploaded logs and documents were kept.", "Analysedateien gelöscht. Hochgeladene Logs und Dokumente bleiben erhalten."));
  }

  return (
    <section className="panel settings-card settings-storage">
      <h3>{tr("Local storage", "Lokaler Speicher")}</h3>
      <p className="muted">{tr("Uploaded logs and documents are user data. Caches and run artifacts can be safely rebuilt.", "Hochgeladene Logs und Dokumente sind Nutzerdaten. Caches und Analysedateien können neu erstellt werden.")}</p>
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
        <button className="ghost" onClick={() => void clearCaches()} type="button">{tr("Clear caches", "Caches löschen")}</button>
        <button className="ghost" onClick={() => void clearRuntime()} type="button">{tr("Clear run artifacts", "Analysedateien löschen")}</button>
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
  const [mode, setMode] = useState<"event_log" | "journey">("event_log");
  return (
    <section className="import-mode-shell">
      <div className="import-mode-picker" role="tablist" aria-label={tr("Import mode", "Importmodus")}>
        <button
          aria-selected={mode === "event_log"}
          className={mode === "event_log" ? "active" : "ghost"}
          onClick={() => setMode("event_log")}
          role="tab"
          type="button"
        >
          {tr("Analyze an event log", "Event Log analysieren")}
        </button>
        <button
          aria-selected={mode === "journey"}
          className={mode === "journey" ? "active" : "ghost"}
          onClick={() => setMode("journey")}
          role="tab"
          type="button"
        >
          {tr("Build from business files", "Aus Geschäftsdaten erstellen")}
        </button>
      </div>
      {mode === "journey" ? <ProcessFirstJourneyBuilder /> : <SingleLogImportScreen />}
    </section>
  );
}

function ProcessFirstJourneyBuilder() {
  const { openUploadedLog } = useWorkbench();
  const [files, setFiles] = useState<File[]>([]);
  const [draft, setDraft] = useState<ProcessDraftResponse | null>(null);
  const [status, setStatus] = useState<"idle" | "loading" | "ready" | "building">("idle");
  const [error, setError] = useState("");
  const [showAdvanced, setShowAdvanced] = useState(false);

  function selectFiles(selected: FileList | null) {
    setFiles(Array.from(selected ?? []).slice(0, 10));
    setDraft(null);
    setError("");
  }

  async function findProcess() {
    if (files.length < 2) return;
    setStatus("loading");
    setError("");
    try {
      const uploaded = await Promise.all(files.map(uploadLog));
      const journey = await createJourney(uploaded.map((log) => log.log_id));
      setDraft(await getProcessDraft(journey.journey_id));
      setStatus("ready");
    } catch (nextError) {
      setError(readUiError(nextError));
      setStatus("idle");
    }
  }

  async function exploreProcess() {
    if (!draft?.stages.length) return;
    setStatus("building");
    setError("");
    try {
      const relationshipIds = draft.advanced_relationships.map((item) => item.suggestion_id);
      await confirmJourneyRelationship(draft.journey_id, relationshipIds);
      await confirmJourneySteps(draft.journey_id, draft.stages);
      const built = await buildJourney(draft.journey_id);
      if (!built.generated_log_id) throw new Error("Traceory could not build the process view.");
      await openUploadedLog(built.generated_log_id);
    } catch (nextError) {
      setError(readUiError(nextError));
      setStatus("ready");
    }
  }

  return (
    <section className="journey-start process-first-start">
      <div className="hero-copy">
        <h2>{tr("Find the work hidden in your files", "Finden Sie die Arbeit in Ihren Dateien")}</h2>
        <p>{tr(
          "Add the files your team uses. Traceory will look for the process they describe.",
          "Fügen Sie die Dateien hinzu, die Ihr Team verwendet. Traceory sucht nach dem Prozess darin.",
        )}</p>
      </div>
      {!draft ? (
        <section className="panel upload-panel">
          <p className="eyebrow">{tr("Step 1", "Schritt 1")}</p>
          <h3>{tr("Add business files", "Geschäftsdateien hinzufügen")}</h3>
          <label
            className="drop-target"
            onDragOver={(event) => event.preventDefault()}
            onDrop={(event) => {
              event.preventDefault();
              selectFiles(event.dataTransfer.files);
            }}
          >
            <strong>{files.length ? tr(`${files.length} files ready`, `${files.length} Dateien bereit`) : tr("Drop CSV or XLSX files here", "CSV- oder XLSX-Dateien hier ablegen")}</strong>
            <span>{tr("or click to browse your computer", "oder klicken, um Ihren Computer zu durchsuchen")}</span>
            <input
              accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              multiple
              onChange={(event) => selectFiles(event.target.files)}
              type="file"
            />
          </label>
          {files.length > 0 && <p className="muted">{files.map((file) => file.name).join(" · ")}</p>}
          <button disabled={files.length < 2 || status === "loading"} onClick={() => void findProcess()} type="button">
            {status === "loading" ? tr("Finding your process...", "Prozess wird gesucht...") : tr("Find my process", "Meinen Prozess finden")}
          </button>
        </section>
      ) : (
        <section className="panel process-draft-panel">
          <p className="eyebrow">{tr("Estimated process", "Geschätzter Prozess")}</p>
          <h3>{tr(draft.title, draft.title)}</h3>
          <p className="muted">{draft.summary}</p>
          {draft.clarification_question ? (
            <section className="input-diagnosis warning">
              <strong>{draft.clarification_question}</strong>
              <span>{tr("Traceory will not combine uncertain files automatically.", "Traceory kombiniert unsichere Dateien nicht automatisch.")}</span>
            </section>
          ) : (
            <ol className="journey-process-preview">
              {draft.stages.map((stage) => <li key={stage.step_id}>{stage.activity_name}</li>)}
            </ol>
          )}
          {draft.warnings.map((warning) => <p className="muted" key={warning}>{warning}</p>)}
          {error && <ErrorMessage message={error} />}
          <div className="journey-reveal-actions">
            <button disabled={!draft.stages.length || status === "building"} onClick={() => void exploreProcess()} type="button">
              {status === "building" ? tr("Opening process...", "Prozess wird geöffnet...") : tr("Looks right — explore process", "Sieht richtig aus — Prozess erkunden")}
            </button>
            <button className="ghost" onClick={() => setShowAdvanced((value) => !value)} type="button">
              {showAdvanced ? tr("Hide file matching", "Dateiabgleich ausblenden") : tr("Something looks wrong", "Etwas sieht falsch aus")}
            </button>
          </div>
          {showAdvanced && (
            <details className="advanced-matching" open>
              <summary>{tr("Advanced file matching", "Erweiterter Dateiabgleich")}</summary>
              <p className="muted">{tr("Use this only when the estimated process needs correction.", "Nutzen Sie dies nur, wenn der geschätzte Prozess korrigiert werden muss.")}</p>
              <JourneyBuilderStart />
            </details>
          )}
        </section>
      )}
      {error && !draft && <ErrorMessage message={error} />}
    </section>
  );
}

function JourneyBuilderStart() {
  const { openUploadedLog } = useWorkbench();
  const [files, setFiles] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);
  const [journey, setJourney] = useState<JourneyRecord | null>(null);
  const [suggestions, setSuggestions] = useState<RelationshipSuggestionsResponse | null>(null);
  const [recipeOptions, setRecipeOptions] = useState<JourneyRecipeCompatibility[]>([]);
  const [selectedRelationshipIds, setSelectedRelationshipIds] = useState<Set<string>>(new Set());
  const [activeRelationshipId, setActiveRelationshipId] = useState<string | null>(null);
  const [status, setStatus] = useState<"idle" | "loading" | "ready" | "confirmed">("idle");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const compatibleRecipes = recipeOptions.filter((option) => option.compatible);
  const incompatibleRecipes = recipeOptions.filter((option) => !option.compatible);
  const visibleRelationships = useMemo(() => {
    const seen = new Set<string>();
    return (suggestions?.suggestions ?? []).filter((item) => {
      const key = [item.left_log_id, item.right_log_id].sort().join(":");
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }, [suggestions]);
  const activeRelationship = suggestions?.suggestions.find(
    (item) => item.suggestion_id === activeRelationshipId,
  ) ?? visibleRelationships[0] ?? null;

  function selectFiles(selected: FileList | null) {
    const nextFiles = Array.from(selected ?? []);
    setFiles(nextFiles.slice(0, 10));
    setJourney(null);
    setSuggestions(null);
    setRecipeOptions([]);
    setSelectedRelationshipIds(new Set());
    setActiveRelationshipId(null);
    setStatus("idle");
    setNotice("");
    setError(nextFiles.length > 10
      ? tr("Add up to ten files at a time. The first ten were selected.", "Fügen Sie bis zu zehn Dateien gleichzeitig hinzu. Die ersten zehn wurden ausgewählt.")
      : "");
  }

  function dropFiles(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setDragging(false);
    selectFiles(event.dataTransfer.files);
  }

  async function inspectRelationship() {
    if (files.length < 2) return;
    setStatus("loading");
    setError("");
    try {
      const uploaded = await Promise.all(files.map(uploadLog));
      const created = await createJourney(uploaded.map((log) => log.log_id));
      setJourney(created);
      const options = await getJourneyRecipeOptions(created.journey_id);
      setRecipeOptions(options);
      if (!options.some((option) => option.compatible)) {
        await loadRelationships(created.journey_id);
      }
      setStatus("ready");
    } catch (nextError) {
      setStatus("idle");
      setError(readUiError(nextError));
    }
  }

  async function loadRelationships(journeyId: string) {
    const found = await getRelationshipSuggestions(journeyId);
    setSuggestions(found);
    setSelectedRelationshipIds(new Set(found.recommended_suggestion_ids));
    setActiveRelationshipId(
      found.recommended_suggestion_ids[0] ?? found.suggestions[0]?.suggestion_id ?? null,
    );
  }

  function toggleRelationship(suggestionId: string) {
    setSelectedRelationshipIds((current) => {
      const next = new Set(current);
      if (next.has(suggestionId)) next.delete(suggestionId);
      else next.add(suggestionId);
      return next;
    });
  }

  async function confirmRelationship() {
    if (!journey || !selectedRelationshipIds.size) return;
    setStatus("loading");
    setError("");
    try {
      const nextJourney = await confirmJourneyRelationship(
        journey.journey_id,
        Array.from(selectedRelationshipIds),
      );
      setJourney(nextJourney);
      setNotice(tr("Files connected. You can undo this change.", "Dateien verbunden. Sie können diese Änderung rückgängig machen."));
      setStatus("confirmed");
    } catch (nextError) {
      setStatus("ready");
      setError(readUiError(nextError));
    }
  }

  async function reuseRecipe(recipeId: string) {
    if (!journey) return;
    setStatus("loading");
    setError("");
    try {
      const nextJourney = await applyJourneyRecipe(journey.journey_id, recipeId);
      setJourney(nextJourney);
      setNotice(tr("Previous setup applied. You can undo this change.", "Vorherige Einrichtung angewendet. Sie können diese Änderung rückgängig machen."));
      setStatus("confirmed");
    } catch (nextError) {
      setStatus("ready");
      setError(readUiError(nextError));
    }
  }

  async function undoLastChange() {
    if (!journey) return;
    setError("");
    try {
      const restored = await undoJourney(journey.journey_id);
      setJourney(restored);
      setNotice("");
      setStatus(restored.status === "review_relationships" ? "ready" : "confirmed");
    } catch (nextError) {
      setError(readUiError(nextError));
    }
  }

  return (
    <section className="journey-builder">
      <div className="hero-copy">
        <p className="eyebrow">{tr("Combine files", "Dateien verbinden")}</p>
        <h2>{tr("Bring related business files together", "Zusammengehörige Geschäftsdateien verbinden")}</h2>
        <p>{tr(
          "Add the files you already use. Traceory suggests what belongs together and asks before making changes.",
          "Fügen Sie Ihre vorhandenen Dateien hinzu. Traceory schlägt Verbindungen vor und fragt vor jeder Änderung.",
        )}</p>
      </div>

      <section className="journey-progress" aria-label={tr("Journey progress", "Journey-Fortschritt")}>
        <span className={files.length >= 2 ? "done" : ""}>{tr("1. Files added", "1. Dateien hinzugefügt")}</span>
        <span className={journey?.confirmed_relationship || journey?.confirmed_relationships.length ? "done" : ""}>{tr("2. Connection checked", "2. Verbindung geprüft")}</span>
        <span className={journey?.status === "steps_confirmed" || journey?.status === "built" ? "done" : ""}>{tr("3. Ready to explore", "3. Bereit zur Analyse")}</span>
      </section>

      <section className="panel journey-upload">
        {journey ? (
          <div className="journey-files-ready">
            <span className="journey-file-icon"><CheckCircle2 size={20} /></span>
            <div>
              <strong>{tr(`${files.length} files added`, `${files.length} Dateien hinzugefügt`)}</strong>
              <span>{files.map((file) => file.name).join(" · ")}</span>
            </div>
            <button className="ghost" onClick={() => selectFiles(null)} type="button">{tr("Change files", "Dateien ändern")}</button>
          </div>
        ) : (
          <>
            <div>
              <p className="eyebrow">{tr("Add files", "Dateien hinzufügen")}</p>
              <h3>{tr("Choose the files that describe one business journey", "Dateien für einen Geschäftsablauf auswählen")}</h3>
              <p className="muted">{tr(
                "Add 2 to 10 CSV or XLSX files. Traceory will suggest how they fit together.",
                "Fügen Sie 2 bis 10 CSV- oder XLSX-Dateien hinzu. Traceory schlägt passende Verbindungen vor.",
              )}</p>
            </div>
            <label
              className={`drop-target compact${dragging ? " dragging" : ""}`}
              onDragEnter={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDragOver={(event) => event.preventDefault()}
              onDrop={dropFiles}
            >
              <strong>{files.length ? tr(`${files.length} files ready`, `${files.length} Dateien bereit`) : tr("Drop related files here", "Zusammengehörige Dateien hier ablegen")}</strong>
              <span>{files.length ? files.map((file) => file.name).join(" · ") : tr("Or click to browse. Your original files stay unchanged.", "Oder zum Auswählen klicken. Ihre Originaldateien bleiben unverändert.")}</span>
              <input
                accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                multiple
                onChange={(event) => selectFiles(event.target.files)}
                type="file"
              />
            </label>
            <button disabled={files.length < 2 || status === "loading"} onClick={() => void inspectRelationship()} type="button">
              {status === "loading" ? tr("Checking how these files fit together...", "Verbindungen zwischen den Dateien werden geprüft...") : tr("Review files", "Dateien prüfen")}
            </button>
          </>
        )}
      </section>

      {error && <ErrorMessage message={error} />}
      {notice && journey?.undo_available && (
        <div className="journey-change-notice" role="status">
          <CheckCircle2 size={18} />
          <span>{notice}</span>
          <button className="ghost" onClick={() => void undoLastChange()} type="button">
            <RotateCcw size={16} /> {tr("Undo", "Rückgängig")}
          </button>
        </div>
      )}
      {compatibleRecipes.length > 0 && journey?.status === "review_relationships" && (
        <section className="panel journey-recipes">
          <div>
            <p className="eyebrow">{tr("Saved setup", "Gespeicherte Einrichtung")}</p>
            <h3>{tr("These files look like a setup you used before", "Diese Dateien passen zu einer früheren Einrichtung")}</h3>
            <p className="muted">{tr(
              "Reuse it to skip the connection checks and continue where you left off.",
              "Verwenden Sie sie erneut und überspringen Sie die Verbindungsprüfung.",
            )}</p>
          </div>
          <div className="journey-recipe-list">
            {compatibleRecipes.map((option) => (
              <article key={option.recipe.recipe_id}>
                <div>
                  <strong>{option.recipe.name}</strong>
                  <small>{tr("Ready to use with these files", "Für diese Dateien bereit")}</small>
                </div>
                <button
                  disabled={status === "loading"}
                  onClick={() => void reuseRecipe(option.recipe.recipe_id)}
                  type="button"
                >
                  {tr("Use previous setup", "Vorherige Einrichtung verwenden")}
                </button>
              </article>
            ))}
          </div>
          {incompatibleRecipes.length > 0 && (
            <details className="journey-incompatible-recipes">
              <summary>{tr(
                `${incompatibleRecipes.length} other saved setup${incompatibleRecipes.length === 1 ? "" : "s"} need review`,
                `${incompatibleRecipes.length} weitere gespeicherte Einrichtung${incompatibleRecipes.length === 1 ? "" : "en"} muss geprüft werden`,
              )}</summary>
              {incompatibleRecipes.map((option) => (
                <p key={option.recipe.recipe_id}><strong>{option.recipe.name}:</strong> {option.reasons.join(" ")}</p>
              ))}
            </details>
          )}
          {!suggestions && (
            <button
              className="ghost"
              disabled={status === "loading"}
              onClick={() => {
                setStatus("loading");
                void loadRelationships(journey.journey_id)
                  .then(() => setStatus("ready"))
                  .catch((nextError) => {
                    setStatus("ready");
                    setError(readUiError(nextError));
                  });
              }}
              type="button"
            >
              {tr("Check different connections instead", "Stattdessen andere Verbindungen prüfen")}
            </button>
          )}
        </section>
      )}
      {suggestions && !visibleRelationships.length && (
        <section className="panel">
          <h3>{tr("No clear connection found", "Keine eindeutige Verbindung gefunden")}</h3>
          <p className="muted">{suggestions.warnings.join(" ")}</p>
        </section>
      )}
      {activeRelationship && suggestions && journey?.status === "review_relationships" && (
        <section className="journey-data-workbench">
          <div className="panel journey-relationship-board">
            <div className="journey-workbench-heading">
              <div>
                <p className="eyebrow">{tr("File workspace", "Datei-Workspace")}</p>
                <h3>{suggestions.files.length} {tr("files in this workspace", "Dateien in diesem Workspace")}</h3>
              </div>
              <button className="ghost" onClick={() => {
                setSuggestions(null);
                setJourney(null);
                setFiles([]);
              }} type="button">{tr("Start over", "Neu beginnen")}</button>
            </div>
            <div className="journey-file-canvas">
              {suggestions.files.map((file, index) => {
                const connected = Array.from(selectedRelationshipIds).some((id) => {
                  const item = suggestions.suggestions.find((suggestion) => suggestion.suggestion_id === id);
                  return Boolean(item && (item.left_log_id === file.log_id || item.right_log_id === file.log_id));
                });
                return (
                  <article className={`journey-file-card${connected ? " connected" : ""}`} key={file.log_id}>
                    <span className="journey-file-icon"><FileText size={20} /></span>
                    <div>
                      <div className="journey-file-title">
                        <strong>{file.likely_role}</strong>
                        {index === 0 && <span>{tr("Main file", "Hauptdatei")}</span>}
                      </div>
                      <p>{file.filename}</p>
                      <div className="journey-file-facts">
                        <span>{file.row_count.toLocaleString()} {tr("rows", "Zeilen")}</span>
                        <span>{file.column_count} {tr("columns", "Spalten")}</span>
                      </div>
                      <div className="journey-column-chips">
                        {file.columns.slice(0, 3).map((column) => <span key={column}>{column}</span>)}
                        {file.columns.length > 3 && <span>+{file.columns.length - 3}</span>}
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
            <div className="journey-connection-list">
              <h4>{tr("Possible connections", "Mögliche Verbindungen")}</h4>
              {visibleRelationships.map((item) => {
                const selected = selectedRelationshipIds.has(item.suggestion_id);
                const confidence = Math.round(Math.min(item.left_match_rate, item.right_match_rate) * 100);
                return (
                  <button
                    className={`journey-connection-card${activeRelationship.suggestion_id === item.suggestion_id ? " active" : ""}`}
                    key={item.suggestion_id}
                    onClick={() => setActiveRelationshipId(item.suggestion_id)}
                    type="button"
                  >
                    <span
                      className={`connection-toggle${selected ? " selected" : ""}`}
                      onClick={(event) => {
                        event.stopPropagation();
                        toggleRelationship(item.suggestion_id);
                      }}
                    >{selected ? "✓" : "+"}</span>
                    <span className="connection-route"><b>{item.left_filename}</b><small>{item.left_column}</small></span>
                    <span className="connection-arrow">↔</span>
                    <span className="connection-route"><b>{item.right_filename}</b><small>{item.right_column}</small></span>
                    <span className="connection-confidence">{confidence}%</span>
                  </button>
                );
              })}
            </div>
          </div>
          <aside className="panel relationship-review journey-connection-inspector">
          <div className="relationship-heading">
            <div>
              <p className="eyebrow">{tr("Suggested match", "Vorgeschlagene Verbindung")}</p>
              <h3>{tr("Do these files belong together?", "Gehören diese Dateien zusammen?")}</h3>
              <p className="muted">{activeRelationship.left_filename} ↔ {activeRelationship.right_filename}</p>
            </div>
            <span className={`relationship-state ${status === "confirmed" ? "confirmed" : ""}`}>
              {status === "confirmed" ? tr("Confirmed", "Bestätigt") : tr("Suggested", "Vorgeschlagen")}
            </span>
          </div>
          <p>{tr(
            `${activeRelationship.matched_distinct_count.toLocaleString()} references appear in both files.`,
            `${activeRelationship.matched_distinct_count.toLocaleString()} Referenzen kommen in beiden Dateien vor.`,
          )}</p>
          <details className="journey-connection-details">
            <summary>{tr("Why Traceory suggested this", "Warum Traceory dies vorschlägt")}</summary>
            <div className="relationship-metrics">
              <Metric label={tr("Found in both", "In beiden gefunden")} value={activeRelationship.matched_distinct_count.toLocaleString()} />
              <Metric label={tr("Only in first file", "Nur in erster Datei")} value={activeRelationship.unmatched_left_distinct_count.toLocaleString()} />
              <Metric label={tr("Only in second file", "Nur in zweiter Datei")} value={activeRelationship.unmatched_right_distinct_count.toLocaleString()} />
              <Metric label={tr("Repeated rows", "Wiederholte Zeilen")} value={(activeRelationship.duplicate_left_rows + activeRelationship.duplicate_right_rows).toLocaleString()} />
            </div>
            <ul className="relationship-rationale">
              {activeRelationship.rationale.map((reason) => <li key={reason}>{reason}</li>)}
            </ul>
            {(activeRelationship.unmatched_left_examples.length > 0 || activeRelationship.unmatched_right_examples.length > 0) && (
              <div className="relationship-examples">
                <span><b>{tr("First file examples", "Beispiele aus erster Datei")}:</b> {activeRelationship.unmatched_left_examples.join(", ") || "—"}</span>
                <span><b>{tr("Second file examples", "Beispiele aus zweiter Datei")}:</b> {activeRelationship.unmatched_right_examples.join(", ") || "—"}</span>
              </div>
            )}
          </details>
          <button className="ghost" onClick={() => toggleRelationship(activeRelationship.suggestion_id)} type="button">
            {selectedRelationshipIds.has(activeRelationship.suggestion_id) ? tr("Do not use this connection", "Diese Verbindung nicht verwenden") : tr("Use this connection", "Diese Verbindung verwenden")}
          </button>
          <button disabled={status === "loading" || status === "confirmed" || !selectedRelationshipIds.size} onClick={() => void confirmRelationship()} type="button">
            {status === "confirmed" ? tr("Connections saved", "Verbindungen gespeichert") : tr(`Use ${selectedRelationshipIds.size} selected connection${selectedRelationshipIds.size === 1 ? "" : "s"}`, `${selectedRelationshipIds.size} ausgewählte Verbindung${selectedRelationshipIds.size === 1 ? "" : "en"} verwenden`)}
          </button>
          </aside>
        </section>
      )}
      {journey && Boolean(journey.confirmed_relationship || journey.confirmed_relationships.length) && journey.status !== "review_relationships" && (
        <section className="panel journey-stage-summary">
          <CheckCircle2 size={20} />
          <div>
            <strong>{tr("File connection confirmed", "Dateiverbindung bestätigt")}</strong>
            <span>{tr(
              `${journey.confirmed_relationships.length || 1} connection${journey.confirmed_relationships.length === 1 ? "" : "s"} will be used`,
              `${journey.confirmed_relationships.length || 1} Verbindung${journey.confirmed_relationships.length === 1 ? "" : "en"} wird verwendet`,
            )}</span>
          </div>
        </section>
      )}
      {journey?.status === "relationship_confirmed" && !journey.warnings_reviewed && (
        <JourneyInvestigation journey={journey} onJourneyChange={(next) => {
          setJourney(next);
          setNotice(tr("Review completed. You can undo this change.", "Prüfung abgeschlossen. Sie können diese Änderung rückgängig machen."));
        }} />
      )}
      {journey?.status === "relationship_confirmed" && journey.warnings_reviewed && (
        <JourneyStepBuilder journey={journey} onJourneyChange={(next) => {
          setJourney(next);
          setNotice(tr("Journey steps confirmed. You can undo this change.", "Journey-Schritte bestätigt. Sie können diese Änderung rückgängig machen."));
        }} />
      )}
      {journey && (journey.status === "steps_confirmed" || journey.status === "built") && (
        <JourneyReveal
          journey={journey}
          onJourneyChange={setJourney}
          onOpenLog={openUploadedLog}
        />
      )}

    </section>
  );
}

function JourneyReveal({
  journey,
  onJourneyChange,
  onOpenLog,
}: {
  journey: JourneyRecord;
  onJourneyChange: (journey: JourneyRecord) => void;
  onOpenLog: (logId: string) => Promise<void>;
}) {
  const [loading, setLoading] = useState(false);
  const [recipeSaved, setRecipeSaved] = useState(Boolean(journey.applied_recipe_id));
  const [error, setError] = useState("");

  async function build() {
    setLoading(true);
    setError("");
    try {
      onJourneyChange(await buildJourney(journey.journey_id));
    } catch (nextError) {
      setError(readUiError(nextError));
    } finally {
      setLoading(false);
    }
  }

  async function saveRecipe() {
    setLoading(true);
    setError("");
    try {
      await saveJourneyRecipe(journey.journey_id);
      setRecipeSaved(true);
    } catch (nextError) {
      setError(readUiError(nextError));
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="panel journey-reveal">
      <div>
        <p className="eyebrow">{tr("Process view", "Prozessansicht")}</p>
        <h3>{journey.generated_log_id
          ? tr("Your process view is ready", "Ihre Prozessansicht ist bereit")
          : tr("Create the process view", "Prozessansicht erstellen")}</h3>
        <p className="muted">{tr(
          "Traceory will combine the confirmed steps into a new analysis. Your original files stay unchanged.",
          "Traceory verbindet die bestätigten Schritte für eine neue Analyse. Ihre Originaldateien bleiben unverändert.",
        )}</p>
      </div>
      {error && <ErrorMessage message={error} />}
      {journey.first_finding && (
        <div className="first-finding">
          <Sparkles size={18} />
          <div>
            <span>{tr("First observed finding", "Erste beobachtete Erkenntnis")}</span>
            <strong>{journey.first_finding}</strong>
          </div>
        </div>
      )}
      <div className="journey-reveal-actions">
        {journey.generated_log_id ? (
          <button onClick={() => void onOpenLog(journey.generated_log_id!)} type="button">
            {tr("Open process map", "Prozesskarte öffnen")}
          </button>
        ) : (
          <button disabled={loading} onClick={() => void build()} type="button">
            {loading ? tr("Building the journey...", "Journey wird erstellt...") : tr("Build journey", "Journey erstellen")}
          </button>
        )}
        <button className="ghost" disabled={loading || recipeSaved} onClick={() => void saveRecipe()} type="button">
          <Save size={16} /> {recipeSaved ? tr("Setup saved", "Einrichtung gespeichert") : tr("Save setup for next time", "Einrichtung speichern")}
        </button>
      </div>
    </section>
  );
}

function JourneyInvestigation({
  journey,
  onJourneyChange,
}: {
  journey: JourneyRecord;
  onJourneyChange: (journey: JourneyRecord) => void;
}) {
  const relationships = journey.confirmed_relationships.length
    ? journey.confirmed_relationships
    : journey.confirmed_relationship
      ? [journey.confirmed_relationship]
      : [];
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  if (!relationships.length) return null;

  async function markReviewed() {
    setLoading(true);
    setError("");
    try {
      onJourneyChange(await markJourneyInvestigationReviewed(journey.journey_id));
    } catch (nextError) {
      setError(readUiError(nextError));
    } finally {
      setLoading(false);
    }
  }

  const tasks = [
    {
      label: tr("Source references without a match", "Quellreferenzen ohne Treffer"),
      count: relationships.reduce((sum, item) => sum + item.unmatched_left_distinct_count, 0),
      examples: relationships.flatMap((item) => item.unmatched_left_examples).slice(0, 5),
    },
    {
      label: tr("Related references without a match", "Verknüpfte Referenzen ohne Treffer"),
      count: relationships.reduce((sum, item) => sum + item.unmatched_right_distinct_count, 0),
      examples: relationships.flatMap((item) => item.unmatched_right_examples).slice(0, 5),
    },
    {
      label: tr("Additional rows sharing a reference", "Zusätzliche Zeilen mit gleicher Referenz"),
      count: relationships.reduce(
        (sum, item) => sum + item.duplicate_left_rows + item.duplicate_right_rows,
        0,
      ),
      examples: [],
    },
  ];
  return (
    <section className="panel journey-investigation">
      <div>
        <p className="eyebrow">{tr("Review before building", "Vor dem Erstellen prüfen")}</p>
        <h3>{tr("A few records need attention", "Einige Datensätze benötigen Aufmerksamkeit")}</h3>
        <p className="muted">{tr(
          "These records stay in the source files and do not block the journey. Matching already ignores surrounding spaces and letter case.",
          "Diese Datensätze bleiben in den Quelldateien und blockieren die Journey nicht. Leerzeichen und Groß-/Kleinschreibung werden beim Abgleich bereits normalisiert.",
        )}</p>
      </div>
      <div className="investigation-tasks">
        {tasks.map((task) => (
          <article key={task.label}>
            <span>{task.label}</span>
            <strong>{task.count.toLocaleString()}</strong>
            <small>{task.examples.length ? task.examples.join(", ") : tr("Inspect repeated matches", "Wiederholte Treffer prüfen")}</small>
          </article>
        ))}
      </div>
      {error && <ErrorMessage message={error} />}
      <button className="ghost" disabled={loading || journey.warnings_reviewed} onClick={() => void markReviewed()} type="button">
        {journey.warnings_reviewed ? tr("Review noted", "Prüfung vermerkt") : tr("Mark as reviewed", "Als geprüft markieren")}
      </button>
    </section>
  );
}

function JourneyStepBuilder({
  journey,
  onJourneyChange,
}: {
  journey: JourneyRecord;
  onJourneyChange: (journey: JourneyRecord) => void;
}) {
  const [preview, setPreview] = useState<JourneyStepPreviewResponse | null>(null);
  const [steps, setSteps] = useState<JourneyStep[]>(journey.confirmed_steps);
  const [loading, setLoading] = useState(!journey.confirmed_steps.length);
  const [error, setError] = useState("");

  useEffect(() => {
    if (journey.confirmed_steps.length) {
      setPreview({
        journey_id: journey.journey_id,
        case_id: null,
        steps: journey.confirmed_steps,
        events: journey.example_journey,
        warnings: [],
      });
      return;
    }
    getJourneyStepSuggestions(journey.journey_id)
      .then((result) => {
        setSteps(result.steps);
        setPreview(result);
      })
      .catch((nextError) => setError(readUiError(nextError)))
      .finally(() => setLoading(false));
  }, [journey.journey_id]);

  async function updateSteps(next: JourneyStep[]) {
    setSteps(next);
    setLoading(true);
    setError("");
    try {
      setPreview(await previewJourneySteps(journey.journey_id, next));
    } catch (nextError) {
      setError(readUiError(nextError));
    } finally {
      setLoading(false);
    }
  }

  function changeStep(index: number, patch: Partial<JourneyStep>) {
    void updateSteps(steps.map((step, itemIndex) => (
      itemIndex === index ? { ...step, ...patch } : step
    )));
  }

  function moveStep(index: number, offset: -1 | 1) {
    const target = index + offset;
    if (target < 0 || target >= steps.length) return;
    const next = [...steps];
    [next[index], next[target]] = [next[target], next[index]];
    void updateSteps(next);
  }

  async function confirmSteps() {
    setLoading(true);
    setError("");
    try {
      onJourneyChange(await confirmJourneySteps(journey.journey_id, steps));
    } catch (nextError) {
      setError(readUiError(nextError));
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="panel step-builder">
      <div>
        <p className="eyebrow">{tr("3. Shape the journey", "3. Journey gestalten")}</p>
        <h3>{tr("Review proposed process steps", "Vorgeschlagene Prozessschritte prüfen")}</h3>
        <p className="muted">{tr(
          "Rename, reorder, or exclude steps. The example below is recalculated from one matched business object.",
          "Benennen, sortieren oder entfernen Sie Schritte. Das Beispiel wird aus einem passenden Geschäftsobjekt neu berechnet.",
        )}</p>
      </div>
      {loading && !preview ? <LoadingPanel title={tr("Finding dated steps", "Datierte Schritte werden gesucht")} text={tr("Reading the connected files.", "Verbundene Dateien werden gelesen.")} /> : (
        <div className="step-editor">
          {steps.map((step, index) => (
            <article className={step.included ? "journey-step-row" : "journey-step-row excluded"} key={step.step_id}>
              <input
                aria-label={tr(`Include ${step.activity_name}`, `${step.activity_name} einschließen`)}
                checked={step.included}
                onChange={(event) => changeStep(index, { included: event.target.checked })}
                type="checkbox"
              />
              <label>
                <span>{step.source_filename} · {step.timestamp_column}</span>
                <input
                  aria-label={tr("Step name", "Schrittname")}
                  onBlur={(event) => changeStep(index, { activity_name: event.target.value.trim() || step.activity_name })}
                  defaultValue={step.activity_name}
                />
              </label>
              <div className="step-order-buttons">
                <button className="ghost" disabled={index === 0} onClick={() => moveStep(index, -1)} title={tr("Move earlier", "Nach oben")} type="button"><ChevronUp size={17} /></button>
                <button className="ghost" disabled={index === steps.length - 1} onClick={() => moveStep(index, 1)} title={tr("Move later", "Nach unten")} type="button"><ChevronDown size={17} /></button>
              </div>
            </article>
          ))}
        </div>
      )}
      {error && <ErrorMessage message={error} />}
      {preview && (
        <section className="journey-example">
          <div>
            <strong>{tr("Example journey", "Beispiel-Journey")}</strong>
            <span>{preview.case_id ? `${tr("Business object", "Geschäftsobjekt")}: ${preview.case_id}` : tr("No example available", "Kein Beispiel verfügbar")}</span>
          </div>
          <ol>
            {preview.events.map((event, index) => (
              <li key={`${event.step_id}-${event.timestamp}-${index}`}>
                <span>{index + 1}</span>
                <div>
                  <strong>{event.activity_name}</strong>
                  <small>{formatShortDateTime(event.timestamp)} · {event.source_filename}</small>
                </div>
              </li>
            ))}
          </ol>
          {preview.warnings.map((warning) => <p className="muted" key={warning}>{warning}</p>)}
        </section>
      )}
      <button
        disabled={loading || (preview?.events.length ?? 0) < 2 || journey.status === "steps_confirmed"}
        onClick={() => void confirmSteps()}
        type="button"
      >
        {journey.status === "steps_confirmed" ? tr("Steps confirmed", "Schritte bestätigt") : tr("Confirm journey steps", "Journey-Schritte bestätigen")}
      </button>
    </section>
  );
}

function SingleLogImportScreen() {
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
    confirmMilestoneConversion,
    profile,
  } = useWorkbench();
  const [file, setFile] = useState<File | null>(null);
  const [mapping, setMapping] = useState<LogColumnMapping>(emptyMapping);
  const [milestonePreview, setMilestonePreview] = useState<MilestonePreviewResponse | null>(null);
  const [milestonePreviewStatus, setMilestonePreviewStatus] = useState<"idle" | "loading" | "loaded" | "error">("idle");
  const [milestonePreviewError, setMilestonePreviewError] = useState("");
  const [milestoneCaseColumn, setMilestoneCaseColumn] = useState("");
  const [milestoneColumns, setMilestoneColumns] = useState<string[]>([]);
  const [milestoneActivityNames, setMilestoneActivityNames] = useState<Record<string, string>>({});
  const [activeImportStep, setActiveImportStep] = useState(1);
  const stepTrackRef = useRef<HTMLDivElement | null>(null);
  const mappingRef = useRef<HTMLElement | null>(null);
  const uploading = uploadStatus === "loading";
  const savingMapping = mappingStatus === "loading";
  const previewColumns = preview?.columns ?? activeLog?.columns ?? [];
  const canConfirmMapping = Boolean(mapping.case_id_column && mapping.activity_column && mapping.timestamp_column);
  const isMilestoneTable = profile?.input_diagnosis.input_type === "milestone_table";
  const milestoneRequest: MilestonePreviewRequest = {
    case_id_column: milestoneCaseColumn || null,
    milestone_columns: milestoneColumns,
    activity_names: milestoneActivityNames,
  };

  useEffect(() => {
    if (!activeLog) {
      setMapping(emptyMapping);
      setMilestonePreview(null);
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
    if (!isMilestoneTable || !profile) return;
    const saved = activeLog?.milestone_mapping;
    const columns = saved?.milestone_columns?.length
      ? saved.milestone_columns
      : profile.input_diagnosis.candidate_milestone_columns;
    setMilestoneCaseColumn(
      saved?.case_id_column
      ?? profile.input_diagnosis.candidate_case_id_column
      ?? "",
    );
    setMilestoneColumns(columns);
    setMilestoneActivityNames(Object.fromEntries(
      columns.map((column) => [
        column,
        saved?.activity_names?.[column] ?? defaultMilestoneName(column),
      ]),
    ));
    setMilestonePreview(null);
    setMilestonePreviewStatus("idle");
  }, [activeLog?.milestone_mapping, isMilestoneTable, profile?.log_id]);

  async function loadMilestonePreview() {
    if (!activeLog || milestonePreviewStatus === "loading") return;
    setMilestonePreviewStatus("loading");
    setMilestonePreviewError("");
    try {
      setMilestonePreview(await getMilestonePreview(activeLog.log_id, milestoneRequest));
      setMilestonePreviewStatus("loaded");
    } catch (error) {
      setMilestonePreviewStatus("error");
      setMilestonePreviewError(readUiError(error));
    }
  }

  function updateMilestoneSelection(column: string, selected: boolean) {
    setMilestoneColumns((columns) =>
      selected ? [...columns, column] : columns.filter((item) => item !== column),
    );
    setMilestonePreview(null);
  }

  function updateMilestoneName(column: string, name: string) {
    setMilestoneActivityNames((names) => ({ ...names, [column]: name }));
    setMilestonePreview(null);
  }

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
        <h2>{tr("Upload an event log", "Event Log hochladen")}</h2>
        <p>{tr("Start with a local CSV or XLSX file. The backend profiles the log and prepares the process map, cases, and variants.", "Beginnen Sie mit einer lokalen CSV- oder XLSX-Datei. Traceory erstellt daraus Prozesskarte, Fälle und Varianten.")}</p>
      </div>

      <div className="import-step-dots" aria-label={tr("Import steps", "Importschritte")}>
        {[1, 2, 3].map((step) => (
          <button
            aria-label={tr(`Go to import step ${step}`, `Zu Importschritt ${step}`)}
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
            <p className="eyebrow">{tr("Step 1", "Schritt 1")}</p>
            <h3>{tr("Choose a CSV or XLSX file", "CSV- oder XLSX-Datei auswählen")}</h3>
            <label
              className="drop-target"
              onDragOver={(event) => event.preventDefault()}
              onDrop={acceptDroppedFile}
            >
              <strong>{file ? file.name : tr("Drop CSV or XLSX here", "CSV oder XLSX hier ablegen")}</strong>
              <span>{file ? tr("Ready to upload", "Bereit zum Hochladen") : tr("or click to browse your computer", "oder klicken, um eine Datei auszuwählen")}</span>
              <input
                accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                disabled={uploading}
                onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                type="file"
              />
            </label>
            <button disabled={!file || uploading} onClick={submitUpload} type="button">
              {uploading ? tr("Uploading...", "Wird hochgeladen...") : tr("Upload and profile", "Hochladen und analysieren")}
            </button>
            {uploadError && <ErrorMessage message={uploadError} />}
          </section>
        </section>

        <section className="import-step">
          <section className="panel">
            <p className="eyebrow">{tr("Step 2", "Schritt 2")}</p>
            <h3>{tr("Review detected structure", "Erkannte Struktur prüfen")}</h3>
            {activeLog ? (
              <div className="summary-list">
                <span>{activeLog.original_filename}</span>
                <strong>{activeLog.row_count ?? tr("Unknown", "Unbekannt")} {tr("rows", "Zeilen")}</strong>
                <span>{activeLog.columns.length} {tr("columns", "Spalten")}</span>
                <span>Log-ID {activeLog.log_id}</span>
              </div>
            ) : (
              <p className="muted">{tr("Upload or open an event log to see detected columns and preview rows.", "Laden oder öffnen Sie ein Event Log, um erkannte Spalten und eine Vorschau zu sehen.")}</p>
            )}
            {profile && (
              <div className={`input-diagnosis ${profile.input_diagnosis.readiness}`}>
                <strong>{inputTypeLabel(profile.input_diagnosis.input_type)}</strong>
                <span>{profile.input_diagnosis.message}</span>
              </div>
            )}
          </section>
          {previewStatus === "loading" && <section className="panel">{tr("Loading preview...", "Vorschau wird geladen...")}</section>}
          {previewError && <ErrorMessage message={previewError} />}
          {preview && <PreviewTable columns={preview.columns} rows={preview.rows} />}
        </section>

        <div className="import-step">
          {mappingError && <ErrorMessage message={mappingError} />}
          {activeLog ? (
            <>
              {isMilestoneTable ? (
                <>
                  <section className="panel mapping-panel">
                    <div>
                      <p className="eyebrow">{tr("Step 3", "Schritt 3")}</p>
                      <h3>{tr("Preview generated events", "Erzeugte Ereignisse prüfen")}</h3>
                      <p className="muted">
                        {tr(
                          "Traceory will turn each non-empty milestone date into an event. This preview does not change the source file.",
                          "Traceory wandelt jeden ausgefüllten Meilenstein in ein Ereignis um. Diese Vorschau ändert die Quelldatei nicht.",
                        )}
                      </p>
                    </div>
                    <div className="milestone-summary">
                      <label className="mapping-field">
                        <span>{tr("Business object ID", "Geschäftsobjekt-ID")}</span>
                        <select
                          value={milestoneCaseColumn}
                          onChange={(event) => {
                            setMilestoneCaseColumn(event.target.value);
                            setMilestonePreview(null);
                          }}
                        >
                          <option value="">{tr("Select column", "Spalte auswählen")}</option>
                          {previewColumns.map((column) => <option key={column} value={column}>{column}</option>)}
                        </select>
                      </label>
                      <strong>{tr("Milestone events", "Meilensteinereignisse")}</strong>
                      <div className="milestone-fields">
                        {profile.input_diagnosis.candidate_milestone_columns.map((column) => (
                          <label key={column}>
                            <input
                              checked={milestoneColumns.includes(column)}
                              onChange={(event) => updateMilestoneSelection(column, event.target.checked)}
                              type="checkbox"
                            />
                            <span>{column}</span>
                            <input
                              aria-label={`${column} activity name`}
                              disabled={!milestoneColumns.includes(column)}
                              onChange={(event) => updateMilestoneName(column, event.target.value)}
                              value={milestoneActivityNames[column] ?? ""}
                            />
                          </label>
                        ))}
                      </div>
                    </div>
                    <button
                      disabled={
                        milestonePreviewStatus === "loading"
                        || !milestoneCaseColumn
                        || milestoneColumns.length < 2
                      }
                      onClick={() => void loadMilestonePreview()}
                      type="button"
                    >
                      {milestonePreviewStatus === "loading"
                        ? tr("Preparing preview...", "Vorschau wird erstellt...")
                        : tr("Preview candidate events", "Ereignisvorschau öffnen")}
                    </button>
                  </section>
                  {milestonePreviewError && <ErrorMessage message={milestonePreviewError} />}
                  {milestonePreview && (
                    <>
                      <section className="panel milestone-result">
                        <strong>{milestonePreview.case_count.toLocaleString()} {tr("objects", "Objekte")} · {milestonePreview.event_count.toLocaleString()} {tr("generated events", "erzeugte Ereignisse")}</strong>
                        {milestonePreview.warnings.length > 0 && (
                          <ul>
                            {milestonePreview.warnings.map((warning) => (
                              <li key={`${warning.code}-${warning.column ?? ""}`}>{warning.message}</li>
                            ))}
                          </ul>
                        )}
                      </section>
                      <PreviewTable
                        columns={["Case ID", "Activity", "Timestamp", "Source row", "Source column"]}
                        rows={milestonePreview.preview_events.map((event) => ({
                          "Case ID": event.case_id,
                          Activity: event.activity,
                          Timestamp: event.timestamp,
                          "Source row": event.source_row_number,
                          "Source column": event.source_column,
                        }))}
                      />
                      <button
                        disabled={savingMapping}
                        onClick={() => void confirmMilestoneConversion(milestoneRequest)}
                        type="button"
                      >
                        {savingMapping
                          ? tr("Building workbench...", "Arbeitsbereich wird erstellt...")
                          : tr("Confirm and build workbench", "Bestätigen und Arbeitsbereich erstellen")}
                      </button>
                    </>
                  )}
                </>
              ) : (
                <>
                  <section className="panel mapping-panel" ref={mappingRef}>
                    <div>
                      <p className="eyebrow">{tr("Step 3", "Schritt 3")}</p>
                      <h3>{tr("Confirm event-log columns", "Event-Log-Spalten bestätigen")}</h3>
                      <p className="muted">
                        {tr("Before the app builds a process map, confirm which columns mean case, activity, and time.", "Bestätigen Sie vor der Erstellung der Prozesskarte die Spalten für Fall, Aktivität und Zeit.")}
                      </p>
                    </div>
                    <div className="mapping-grid">
                      <MappingSelect columns={previewColumns} label={tr("Case ID", "Fall-ID")} required value={mapping.case_id_column} onChange={(value) => setMappingColumn("case_id_column", value)} />
                      <MappingSelect columns={previewColumns} label={tr("Activity", "Aktivität")} required value={mapping.activity_column} onChange={(value) => setMappingColumn("activity_column", value)} />
                      <MappingSelect columns={previewColumns} label={tr("Timestamp", "Zeitstempel")} required value={mapping.timestamp_column} onChange={(value) => setMappingColumn("timestamp_column", value)} />
                      <MappingSelect columns={previewColumns} label={tr("Resource", "Ressource")} value={mapping.resource_column} onChange={(value) => setMappingColumn("resource_column", value)} />
                    </div>
                    <button disabled={!canConfirmMapping || savingMapping} onClick={() => void confirmColumnMapping(mapping)} type="button">
                      {savingMapping ? tr("Opening map...", "Karte wird geöffnet...") : tr("Confirm mapping and build workbench", "Zuordnung bestätigen und Arbeitsbereich erstellen")}
                    </button>
                  </section>
                  <Table
                    title={tr("Detected columns", "Erkannte Spalten")}
                    columns={[tr("Column", "Spalte"), tr("Detected role", "Erkannte Rolle")]}
                    rows={activeLog.columns.map((column) => [column, roleForUploadColumn(column, activeLog, mapping)])}
                  />
                  {profile && (
                    <section className="panel">
                      <h3>{tr("Validation", "Validierung")}</h3>
                      {profile.validation_issues.length ? (
                        <ul>{profile.validation_issues.map((issue) => <li key={issue.code + issue.message}>{issue.severity}: {issue.message}</li>)}</ul>
                      ) : (
                        <p className="muted">{tr("No validation issues reported.", "Keine Validierungsprobleme gefunden.")}</p>
                      )}
                    </section>
                  )}
                </>
              )}
            </>
          ) : (
            <section className="panel">
              <p className="eyebrow">{tr("Step 3", "Schritt 3")}</p>
              <h3>{tr("Confirm event-log columns", "Event-Log-Spalten bestätigen")}</h3>
              <p className="muted">{tr("Upload or open a saved log first.", "Laden oder öffnen Sie zuerst ein gespeichertes Log.")}</p>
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
    if (!window.confirm(tr(`Delete ${group.logs.length} saved upload(s) for ${group.filename}?`, `${group.logs.length} gespeicherte Upload(s) für ${group.filename} löschen?`))) return;
    for (const log of group.logs) await deleteUploadedLog(log.log_id);
    await loadRecentLogs();
  }

  async function deleteAllLogs() {
    if (!recentLogs.length) return;
    if (!window.confirm(tr(`Delete all ${recentLogs.length} saved upload(s)?`, `Alle ${recentLogs.length} gespeicherten Uploads löschen?`))) return;
    for (const log of recentLogs) await deleteUploadedLog(log.log_id);
    await loadRecentLogs();
  }

  return (
    <section className="screen-grid">
      <section className="panel">
        <div className="table-heading">
          <PageIntro title={tr("Saved logs", "Gespeicherte Logs")} description={tr("Open an uploaded log without uploading it again.", "Öffnen Sie ein bereits hochgeladenes Log ohne erneuten Upload.")} />
          <div className="button-row">
            <button className="ghost" onClick={() => void loadRecentLogs()} type="button">{tr("Refresh", "Aktualisieren")}</button>
            <button
              className="ghost recent-log-delete"
              disabled={!recentLogs.length || recentLogsStatus === "loading"}
              onClick={() => void deleteAllLogs()}
              type="button"
            >
              {tr("Delete all", "Alle löschen")}
            </button>
          </div>
        </div>
      </section>
      {recentLogsStatus === "loading" && <section className="panel">{tr("Loading saved logs...", "Gespeicherte Logs werden geladen...")}</section>}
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
            <span className="muted">{group.latest.row_count ?? tr("Unknown", "Unbekannt")} {tr("rows", "Zeilen")} / {group.latest.columns.length} {tr("columns", "Spalten")}</span>
            <div className="button-row">
              <button onClick={() => void openUploadedLog(group.latest.log_id)} type="button">{tr("Open latest", "Neueste öffnen")}</button>
              <button className="ghost recent-log-delete" onClick={() => void deleteGroup(group)} type="button">{tr("Delete", "Löschen")}</button>
            </div>
            {group.logs.length > 1 && (
              <details className="saved-log-versions">
                <summary>{group.logs.length} {tr("saved versions", "gespeicherte Versionen")}</summary>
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
          <section className="panel"><p className="muted">{tr("No saved uploads yet.", "Noch keine gespeicherten Uploads.")}</p></section>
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
        <PageIntro title={tr("Overview", "Übersicht")} description={tr("Understand the process flow, context, and core performance evidence.", "Verstehen Sie Prozessablauf, Kontext und zentrale Leistungskennzahlen.")} />
        <OverviewTabs active="map" onChange={setScreen} />
        {activeLog && (
          <section className="process-context-card">
            <div className="process-context-heading">
              <div>
                <h3>{tr("Estimated process context", "Geschätzter Prozesskontext")}</h3>
                <p className="muted">{tr("Used as metadata for later agent questions and domain-specific KPI ideas.", "Wird als Kontext für spätere Agentenfragen und domänenspezifische KPI-Ideen verwendet.")}</p>
              </div>
              <div className="button-row">
                <button
                  className="ghost icon-button"
                  disabled={processContextStatus === "loading"}
                  onClick={() => void inferLogProcessContext()}
                  type="button"
                >
                  {processContextStatus === "loading" ? tr("Asking AI...", "KI wird gefragt...") : tr("Ask AI", "KI fragen")}
                </button>
                <button className="ghost icon-button" onClick={() => setEditingProcessContext((value) => !value)} type="button">
                  {"\u270E"} {tr("Edit", "Bearbeiten")}
                </button>
              </div>
            </div>
            {editingProcessContext ? (
              <>
                <textarea
                  aria-label={tr("Process context", "Prozesskontext")}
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
                    {processContextStatus === "loading" ? tr("Saving...", "Wird gespeichert...") : tr("Save context", "Kontext speichern")}
                  </button>
                  {processContextError && <span className="error-text">{processContextError}</span>}
                </div>
              </>
            ) : loadingContext ? (
              <LoadingPanel title={tr("Asking AI...", "KI wird gefragt...")} text={tr("Inspecting activity names and log metadata.", "Aktivitätsnamen und Log-Metadaten werden geprüft.")} />
            ) : (
              <p className="process-context-summary">{activeLog.process_context?.summary ?? tr("No process context yet.", "Noch kein Prozesskontext vorhanden.")}</p>
            )}
            {processContextError && <span className="error-text">{processContextError}</span>}
          </section>
        )}
        <div className="page-toolbar" aria-label={tr("Process map controls", "Steuerung der Prozesskarte")}>
          <div className="segmented">
            <MetricToggle metric="frequency" active={processMapMetric} onSelect={setProcessMapMetric} />
            <MetricToggle metric="performance" active={processMapMetric} onSelect={setProcessMapMetric} />
          </div>
          <label className="inline-slider">
            {tr("Variant paths", "Variantenpfade")} <strong>{Math.min(topVariantPaths, maxVariantPaths)}</strong>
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
          {loadingMap && <MapLoadingOverlay label={tr("Building process map...", "Prozesskarte wird erstellt...")} />}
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
            <p className="empty-state">{tr("No process map data available.", "Keine Prozesskartendaten verfügbar.")}</p>
          )}
        </div>
      </section>
      <aside className="right-panel inspector-panel">
        <h2>{tr("Inspector", "Details")}</h2>
        {loadingProfile ? <LoadingMetric label={tr("Cases", "Fälle")} /> : <Metric label={tr("Cases", "Fälle")} value={uiProfile?.caseCount ?? tr("Not available", "Nicht verfügbar")} />}
        {loadingProfile ? <LoadingMetric label={tr("Events", "Events")} /> : <Metric label={tr("Events", "Events")} value={uiProfile?.eventCount ?? tr("Not available", "Nicht verfügbar")} />}
        {loadingProfile ? <LoadingMetric label={tr("Activities", "Aktivitäten")} /> : <Metric label={tr("Activities", "Aktivitäten")} value={uiProfile?.activityCount ?? tr("Not available", "Nicht verfügbar")} />}
        {loadingMap ? <LoadingMetric label={tr("Edges", "Kanten")} /> : <Metric label={tr("Edges", "Kanten")} value={String(processMap?.summary.edge_count ?? 0)} />}
        {loadingMap ? <LoadingMetric label={tr("Start activities", "Startaktivitäten")} /> : <Metric label={tr("Start activities", "Startaktivitäten")} value={String(processMap?.summary.start_activity_count ?? 0)} />}
        {loadingMap ? <LoadingMetric label={tr("End activities", "Endaktivitäten")} /> : <Metric label={tr("End activities", "Endaktivitäten")} value={String(processMap?.summary.end_activity_count ?? 0)} />}
        {uiMap.warnings.length > 0 && (
          <section className="warning-panel">
            <h3>{tr("Map warnings", "Hinweise zur Karte")}</h3>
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

  if (profileStatus === "loading") return <section className="panel">{tr("Loading statistics...", "Kennzahlen werden geladen...")}</section>;
  if (profileError) return <ErrorMessage message={profileError} onRetry={retryProfile} />;
  if (!uiProfile) return <section className="panel">{tr("Upload an event log to view statistics.", "Laden Sie ein Event Log hoch, um Kennzahlen anzuzeigen.")}</section>;

  return (
    <div className="screen-grid">
      <div>
        <PageIntro title={tr("Overview", "Übersicht")} description={tr("Review the core process measures and most common execution paths.", "Prüfen Sie zentrale Prozesskennzahlen und die häufigsten Ablaufpfade.")} />
        <OverviewTabs active="statistics" onChange={setScreen} />
      </div>
      <section className="panel kpi-grid">
        <Metric className="primary-kpi" label={tr("Cases", "Fälle")} value={uiProfile.caseCount} />
        <Metric className="primary-kpi" label="Events" value={uiProfile.eventCount} />
        <Metric className="primary-kpi" label={tr("Activities", "Aktivitäten")} value={uiProfile.activityCount} />
        <Metric className="primary-kpi time-range-kpi" label={tr("Time range", "Zeitraum")} value={uiProfile.timeRange} />
        <Metric className="primary-kpi" label={tr("Avg duration", "Ø Dauer")} value={uiProfile.averageDuration} />
        <Metric className="primary-kpi" label={tr("Median duration", "Median-Dauer")} value={uiProfile.medianDuration} />
      </section>
      {calculatedKpis.length > 0 && (
        <section className="panel domain-kpi-panel">
          <h3>{"\u2605"} {tr("Agent-suggested domain KPIs", "Vom Agenten vorgeschlagene Domänen-KPIs")}</h3>
          <p className="muted">{tr("Calculated when the current event log has enough matching evidence. Hover a card to see the calculation reference.", "Werden berechnet, wenn das Event Log genügend passende Evidenz enthält. Bewegen Sie den Mauszeiger über eine Karte, um die Berechnungsgrundlage zu sehen.")}</p>
          <div className="domain-kpi-grid">
            {calculatedKpis.map((kpi) => (
              <article className="domain-kpi-card" key={kpi.label}>
                <span>{"\u2605"} {kpi.label}</span>
                <strong>{kpi.value}</strong>
                <div className="domain-kpi-tooltip">
                  <strong>{tr("Reference", "Referenz")}</strong>
                  <p>{kpi.reference}</p>
                </div>
              </article>
            ))}
          </div>
        </section>
      )}
      <Collapsible title={tr("Top activities", "Häufigste Aktivitäten")} open>
        <Table title="" columns={[tr("Activity", "Aktivität"), "Events"]} rows={uiProfile.topActivities.slice(0, 5)} />
      </Collapsible>
      {variantsError && <ErrorMessage message={variantsError} onRetry={retryVariants} />}
      <Collapsible title={tr("Variants", "Varianten")}>
        {variantsStatus === "loading" ? (
          <section className="panel">{tr("Loading variants...", "Varianten werden geladen...")}</section>
        ) : variants ? (
          <VariantTable variants={variants} limit={5} />
        ) : (
          <Table title="" columns={[tr("Sequence", "Sequenz"), tr("Cases", "Fälle")]} rows={uiProfile.topVariants.slice(0, 5)} />
        )}
      </Collapsible>
      <Collapsible title={tr("Compare variants", "Varianten vergleichen")}>
        <VariantComparisonPanel logId={activeLog?.log_id ?? null} variants={variants} />
      </Collapsible>
      <Collapsible title={tr("Bottleneck candidates", "Engpasskandidaten")}>
        <Table title="" columns={[tr("Transition", "Übergang"), tr("Avg waiting", "Ø Wartezeit")]} rows={uiProfile.bottlenecks.slice(0, 5)} />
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
        <PageIntro title={tr("Cases", "Fälle")} description={tr("Filter case groups and inspect the filtered process map.", "Filtern Sie Fallgruppen und untersuchen Sie die gefilterte Prozesskarte.")} />
        <div className="case-filter-card">
          <h3>{tr("Filter cases", "Fälle filtern")}</h3>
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
        {casesStatus === "loading" && <p className="muted">{tr("Loading cases...", "Fälle werden geladen...")}</p>}
        {casesError && <ErrorMessage message={casesError} />}
        <section className="case-filter-summary">
          <h3>{selectedFilter?.label ?? (selectedCaseFilterKey === "custom" ? tr("Custom filter", "Benutzerdefinierter Filter") : tr("All cases", "Alle Fälle"))}</h3>
          <strong>{(cases?.filtered_cases ?? 0).toLocaleString()}</strong>
          <p className="muted">{tr("matching cases from", "passende Fälle von")} {(cases?.total_cases ?? 0).toLocaleString(localeTag())} {tr("total cases", "Fällen insgesamt")}</p>
          {selectedFilter && <p>{selectedFilter.description}</p>}
          <ActiveFilterSummary context={caseFilterContext} />
          {casesStatus === "loaded" && cases?.filtered_cases === 0 && (
            <p className="empty-guidance">{tr("No cases match these filters. Widen the date or duration range, or clear one condition.", "Keine Fälle entsprechen diesen Filtern. Erweitern Sie den Datums- oder Dauerbereich oder entfernen Sie eine Bedingung.")}</p>
          )}
        </section>
      </section>
      <section className="panel case-detail">
        <div className="page-toolbar">
          <div>
            <h3>{selectedFilter?.label ?? (selectedCaseFilterKey === "custom" ? tr("Custom filter", "Benutzerdefinierter Filter") : tr("All cases", "Alle Fälle"))} {tr("process map", "Prozesskarte")}</h3>
            <p className="muted">{tr("This map reflects the selected case filter.", "Diese Karte berücksichtigt den ausgewählten Fallfilter.")}</p>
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
          {processMapStatus === "loading" && <MapLoadingOverlay label={tr("Updating filtered map...", "Gefilterte Karte wird aktualisiert...")} />}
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
            <p className="muted">{tr("No process map available for this filter.", "Für diesen Filter ist keine Prozesskarte verfügbar.")}</p>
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
      <summary>{tr("More filters", "Weitere Filter")}</summary>
      <p className="filter-help">{tr("Choices and limits come from this event log.", "Auswahl und Grenzen stammen aus diesem Event Log.")}</p>
      {metadataError && <ErrorMessage message={metadataError} />}
      <div className="case-filter-fields">
        <label>{tr("From", "Von")}<input max={timeMax} min={timeMin} type="datetime-local" value={draft.startTime} onChange={(event) => setDraft({ ...draft, startTime: event.target.value })} /></label>
        <label>{tr("To", "Bis")}<input max={timeMax} min={timeMin} type="datetime-local" value={draft.endTime} onChange={(event) => setDraft({ ...draft, endTime: event.target.value })} /></label>
        <label>{tr("Activity", "Aktivität")}<select value={draft.activity} onChange={(event) => setDraft({ ...draft, activity: event.target.value })}><option value="">{tr("Any activity", "Beliebige Aktivität")}</option>{metadata?.activities.map((item) => <option key={item.value} value={item.value}>{item.value} ({item.case_count})</option>)}</select></label>
        <label>{tr("Variant", "Variante")}<select value={draft.variant} onChange={(event) => setDraft({ ...draft, variant: event.target.value })}><option value="">{tr("Any execution path", "Beliebiger Ablaufpfad")}</option>{metadata?.variants.map((item) => <option key={item.value} value={item.value}>{shortVariant(item.value)} ({item.case_count})</option>)}</select></label>
        <label>{tr("Minimum duration (hours)", "Mindestdauer (Stunden)")}<input max={durationMaxHours} min={durationMinHours} step="0.1" type="number" value={draft.minHours} onChange={(event) => setDraft({ ...draft, minHours: event.target.value })} /></label>
        <label>{tr("Maximum duration (hours)", "Höchstdauer (Stunden)")}<input max={durationMaxHours} min={durationMinHours} step="0.1" type="number" value={draft.maxHours} onChange={(event) => setDraft({ ...draft, maxHours: event.target.value })} /></label>
        <label>{tr("Attribute", "Attribut")}<select value={draft.attributeColumn} onChange={(event) => setDraft({ ...draft, attributeColumn: event.target.value, attributeValue: "" })}><option value="">{tr("No attribute", "Kein Attribut")}</option>{metadata?.attribute_columns.map((column) => <option key={column}>{column}</option>)}</select></label>
        <label>{tr("Attribute value", "Attributwert")}<select disabled={!draft.attributeColumn} value={draft.attributeValue} onChange={(event) => setDraft({ ...draft, attributeValue: event.target.value })}><option value="">{tr("Choose a value", "Wert auswählen")}</option>{metadata?.attribute_values.map((item) => <option key={item.value} value={item.value}>{item.value} ({item.case_count})</option>)}</select></label>
      </div>
      <div className="filter-presets">
        <button onClick={() => setDraft({ ...draft, startTime: timeMin, endTime: timeMax })} type="button">{tr("Entire log", "Gesamtes Log")}</button>
        {metadata?.duration_p50_seconds != null && <button onClick={() => setDraft({ ...draft, minHours: secondsToHours(metadata.duration_p50_seconds) })} type="button">{tr("At least median", "Mindestens Median")}</button>}
        {metadata?.duration_p80_seconds != null && <button onClick={() => setDraft({ ...draft, minHours: secondsToHours(metadata.duration_p80_seconds) })} type="button">{tr("Slowest 20%", "Langsamste 20 %")}</button>}
        {metadata?.duration_p95_seconds != null && <button onClick={() => setDraft({ ...draft, minHours: secondsToHours(metadata.duration_p95_seconds) })} type="button">{tr("Slowest 5%", "Langsamste 5 %")}</button>}
      </div>
      {invalid && <p className="filter-validation">{tr("Check the selected range and complete the attribute value.", "Prüfen Sie den ausgewählten Bereich und ergänzen Sie den Attributwert.")}</p>}
      <div className="filter-actions">
        <button className="primary-button" disabled={invalid} onClick={apply} type="button">{tr("Apply filters", "Filter anwenden")}</button>
        <button onClick={clear} type="button">{tr("Clear", "Zurücksetzen")}</button>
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
              <span>{tr("PROCESS COPILOT", "PROZESS-COPILOT")}</span>
              <h2>{tr("Process Analyst", "Prozessanalyst")}</h2>
              <p>{tr("Answers grounded in the active event log", "Antworten auf Grundlage des aktiven Event Logs")}</p>
            </div>
          </div>
          <div className="agent-header-actions">
            <span className="agent-scope-pill">
              <Database size={15} />
              {cases ? `${cases.filtered_cases.toLocaleString(localeTag())} ${tr("cases in scope", "Fälle im Umfang")}` : tr("Loading scope", "Umfang wird geladen")}
            </span>
            {activeRun && (
              <button className="ghost compact-icon-button" onClick={() => setScreen("artifacts")} title={tr("Open run files", "Analysedateien öffnen")} type="button">
                <FolderOpen size={17} />
                {tr("Run files", "Analysedateien")}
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
                <span className="message-author">{message.role === "user" ? tr("You", "Sie") : tr("Process Analyst", "Prozessanalyst")}</span>
                <p>{message.text}</p>
                {message.role === "assistant" && message.runId && (
                  <span className="message-result-status"><CheckCircle2 size={14} /> {tr("Analysis complete", "Analyse abgeschlossen")}</span>
                )}
              </article>
            </div>
          ))}

          {running && (
            <div className="agent-message-row assistant">
              <span className="message-avatar active"><LoaderCircle size={17} /></span>
              <article className="agent-activity-card">
                <div>
                  <strong>{phase === "queued" ? tr("Preparing your analysis", "Analyse wird vorbereitet") : tr("Analyzing your process", "Ihr Prozess wird analysiert")}</strong>
                  <span>
                    {phase === "queued"
                      ? tr("Setting up the run and analysis scope.", "Analyse und Umfang werden vorbereitet.")
                      : tr("Collecting evidence and coordinating specialists.", "Evidenz wird gesammelt und Spezialisten werden koordiniert.")}
                  </span>
                </div>
                <div className="agent-activity-steps" aria-label={tr("Analysis in progress", "Analyse läuft")}>
                  <span className={phase === "queued" ? "active" : "done"}>{tr("Plan", "Plan")}</span>
                  <span className={phase === "running" ? "active" : ""}>{tr("Evidence", "Evidenz")}</span>
                  <span>{tr("Answer", "Antwort")}</span>
                </div>
              </article>
            </div>
          )}

          {error && (
            <div className="agent-message-row assistant error">
              <span className="message-avatar"><Bot size={17} /></span>
              <article className="agent-message">
                <span className="message-author">{tr("Analysis interrupted", "Analyse unterbrochen")}</span>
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
  const prompts = getAppLocale() === "de"
    ? [
        ["Verzögerungen finden", "Was sind die wichtigsten Engpässe?"],
        ["Nacharbeit prüfen", "Wo tritt Nacharbeit auf?"],
        ["Verbesserungen priorisieren", "Welche Schritte sollten wir zuerst verbessern?"],
        ["Automatisierung prüfen", "Was könnte sicher automatisiert werden?"],
      ]
    : [
        ["Find delays", "What are the main bottlenecks?"],
        ["Inspect rework", "Where does rework appear?"],
        ["Prioritize improvements", "Which steps should we improve first?"],
        ["Explore automation", "What could be safely automated?"],
      ];

  return (
    <div className="agent-welcome">
      <span className="welcome-icon"><Sparkles size={24} /></span>
      <h3>{tr("What would you like to understand?", "Was möchten Sie verstehen?")}</h3>
      <p>{processName || tr("Ask about flow, delays, rework, cases, policy, or safe next actions.", "Fragen Sie nach Ablauf, Verzögerungen, Nacharbeit, Fällen, Richtlinien oder sicheren nächsten Schritten.")}</p>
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
    setStatus(tr("Adding document...", "Dokument wird hinzugefügt..."));
    try {
      await uploadDocument(activeLog.log_id, file);
      setDocuments(await listDocuments(activeLog.log_id));
      setStatus(tr("Available to the policy specialist.", "Für den Richtlinienspezialisten verfügbar."));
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
        <div><FileText size={17} /><h3>{tr("Knowledge", "Wissensbasis")}</h3></div>
        <label className="side-icon-button" title={tr("Add process document", "Prozessdokument hinzufügen")}>
          <FilePlus2 size={17} />
          <span className="sr-only">{tr("Add document", "Dokument hinzufügen")}</span>
          <input accept=".md,.txt,.pdf,text/markdown,text/plain,application/pdf" onChange={(event) => void add(event.target.files?.[0])} type="file" />
        </label>
      </header>
      <p className="agent-side-copy">{tr("Policies, SOPs, and SLAs. PDF text is extracted once and cached locally; only relevant passages are sent to the agent.", "Richtlinien, SOPs und SLAs. PDF-Text wird einmal extrahiert und lokal zwischengespeichert; nur relevante Abschnitte werden an den Agenten gesendet.")}</p>
      {documents.length ? (
        <ul className="knowledge-list">
          {documents.map((document) => (
            <li key={document.document_id}>
              <FileText size={15} />
              <span title={document.filename}>{document.filename}</span>
              <button aria-label={tr(`Remove ${document.filename}`, `${document.filename} entfernen`)} className="text-button" onClick={() => void remove(document.document_id)} type="button">{tr("Remove", "Entfernen")}</button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="agent-side-empty">{tr("No supporting documents", "Keine unterstützenden Dokumente")}</p>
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
        <PageIntro title={tr("Artifacts", "Analysedateien")} description={tr("Open generated run files, traces, and visualization artifacts.", "Öffnen Sie erzeugte Ergebnisdateien, Traces und Visualisierungen.")} />
        <p className="muted">{activeRun ? tr(`Artifacts for run ${activeRun.run_id}`, `Dateien für Analyse ${activeRun.run_id}`) : tr("Run the agent before opening artifacts.", "Führen Sie zuerst eine Agentenanalyse aus.")}</p>
      </section>
      {artifactsStatus === "loading" && <section className="panel">{tr("Loading artifacts...", "Analysedateien werden geladen...")}</section>}
      {artifactsError && <ErrorMessage message={artifactsError} onRetry={retryArtifacts} />}
      <section className="panel table-panel">
        <h3>{tr("Run artifacts", "Analysedateien")}</h3>
        {rows.length ? (
          <table>
            <thead><tr>{[tr("File", "Datei"), tr("Kind", "Typ"), tr("Size", "Größe"), tr("Created", "Erstellt"), tr("Download", "Öffnen")].map((column) => <th key={column}>{column}</th>)}</tr></thead>
            <tbody>
              {artifacts.map((artifact, index) => (
                <tr key={artifact.artifact_id}>
                  {rows[index].map((cell, cellIndex) => <td key={`${artifact.artifact_id}-${cellIndex}`}>{cell}</td>)}
                  <td><a href={artifactUrl(artifact.run_id, artifact.artifact_id)}>{tr("Open", "Öffnen")}</a></td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="muted">{tr("No artifacts available for the active run.", "Für die aktive Analyse sind keine Dateien verfügbar.")}</p>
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
        <span>{tr("CONTEXT", "KONTEXT")}</span>
        <h2>{tr("Analysis workspace", "Analysebereich")}</h2>
      </header>

      <section className="agent-side-section">
        <div className="agent-side-heading">
          <div><Database size={17} /><h3>{tr("Dataset", "Datensatz")}</h3></div>
        </div>
        <strong className="dataset-name" title={activeLog?.original_filename}>{activeLog?.original_filename ?? tr("No log selected", "Kein Log ausgewählt")}</strong>
        <div className="context-metrics">
          <div><span>{tr("Cases in scope", "Fälle im Umfang")}</span><strong>{cases?.filtered_cases.toLocaleString(localeTag()) ?? "..."}</strong></div>
          <div><span>Events</span><strong>{activeLog?.row_count?.toLocaleString() ?? "..."}</strong></div>
        </div>
        <ActiveFilterSummary context={caseFilterContext} />
      </section>

      <DocumentPanel />

      {activeRun && (
        <section className="agent-side-section">
          <div className="agent-side-heading">
            <div>{phase === "queued" || phase === "running" ? <LoaderCircle className="spin" size={17} /> : <CheckCircle2 size={17} />}<h3>{tr("Latest analysis", "Letzte Analyse")}</h3></div>
          </div>
          <p className="agent-side-copy">{runStatusLabel(activeRun)}</p>
          <button className="side-link-button" onClick={() => setScreen("artifacts")} type="button">
            <FolderOpen size={16} /> {tr("Open run files", "Analysedateien öffnen")}
          </button>
        </section>
      )}

      {activeRun?.approval_id && (
        <section className="agent-side-section decision-section">
          <h3>{tr("Approval needed", "Freigabe erforderlich")}</h3>
          <p className="agent-side-copy">{tr("Approve a simulation only. No production action will run.", "Es wird nur eine Simulation freigegeben. Es erfolgt keine Produktivaktion.")}</p>
          <p>{tr("Status", "Status")}: <strong>{approval?.status ?? tr("pending", "ausstehend")}</strong></p>
          {approvalError && <ErrorMessage message={approvalError} />}
          <div className="stacked-actions">
            <button disabled={approvalStatus === "loading"} onClick={() => submitApprovalDecision("approve")} type="button">{tr("Approve simulation", "Simulation freigeben")}</button>
            <button className="ghost" disabled={approvalStatus === "loading"} onClick={() => submitApprovalDecision("reject")} type="button">{tr("Reject", "Ablehnen")}</button>
            <button className="text-button" disabled={approvalStatus === "loading"} onClick={() => submitApprovalDecision("skip")} type="button">{tr("Skip for now", "Vorerst überspringen")}</button>
          </div>
        </section>
      )}

      {activeRun?.tool_proposal_id && (
        <section className="agent-side-section decision-section">
          <h3>{tr("Analysis capability proposed", "Analysefunktion vorgeschlagen")}</h3>
          <p className="agent-side-copy">{tr("A missing read-only analysis capability needs review.", "Eine fehlende schreibgeschützte Analysefunktion muss geprüft werden.")}</p>
          <p>{tr("Status", "Status")}: <strong>{toolProposal?.status ?? tr("pending", "ausstehend")}</strong></p>
          {toolProposalError && <ErrorMessage message={toolProposalError} />}
          <div className="stacked-actions">
            <button disabled={toolProposalStatus === "loading"} onClick={() => submitToolProposalDecision("approve")} type="button">{tr("Approve proposal", "Vorschlag freigeben")}</button>
            <button className="ghost" disabled={toolProposalStatus === "loading"} onClick={() => submitToolProposalDecision("reject")} type="button">{tr("Reject", "Ablehnen")}</button>
            <button className="text-button" disabled={toolProposalStatus === "loading"} onClick={() => submitToolProposalDecision("skip")} type="button">{tr("Skip for now", "Vorerst überspringen")}</button>
          </div>
        </section>
      )}

      <section className="agent-side-section safety-section">
        <div className="agent-side-heading">
          <div><ShieldCheck size={17} /><h3>{tr("Simulation-safe", "Sichere Simulation")}</h3></div>
        </div>
        <p className="agent-side-copy">{tr("The analyst can inspect data and propose actions. It cannot send emails, update systems, or execute production RPA.", "Der Analyst kann Daten prüfen und Aktionen vorschlagen. Er kann keine E-Mails senden, Systeme ändern oder produktive RPA ausführen.")}</p>
      </section>
    </aside>
  );
}

function PageIntro({ title, description }: { title: string; description: string }) {
  return (
    <div className="page-intro">
      <div>
        <p className="eyebrow">{tr("Workspace", "Arbeitsbereich")}</p>
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
    </div>
  );
}

function OverviewTabs({ active, onChange }: { active: "map" | "statistics"; onChange: (screen: ScreenId) => void }) {
  return (
    <nav aria-label={tr("Overview sections", "Bereiche der Übersicht")} className="segmented overview-tabs">
      <button className={active === "map" ? "active" : ""} onClick={() => onChange("map")} type="button">{tr("Process", "Prozess")}</button>
      <button className={active === "statistics" ? "active" : ""} onClick={() => onChange("statistics")} type="button">{tr("Measures", "Kennzahlen")}</button>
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
        aria-label={tr("Ask the process analyst", "Prozessanalysten fragen")}
        disabled={!activeLog}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            submit();
          }
        }}
        placeholder={tr("Ask about bottlenecks, rework, cases, policy, or improvement opportunities...", "Fragen Sie nach Engpässen, Nacharbeit, Fällen, Richtlinien oder Verbesserungsmöglichkeiten...")}
        rows={1}
        value={text}
      />
      <div className="composer-footer">
        <span>{activeLog ? tr("Uses this log, active filters, and connected process documents", "Verwendet dieses Log, aktive Filter und verknüpfte Prozessdokumente") : tr("Select an event log to begin", "Wählen Sie zum Start ein Event Log")}</span>
        <button aria-label={tr("Send question", "Frage senden")} className="send-button" disabled={!activeLog || running || !text.trim()} title={tr("Send question", "Frage senden")} type="submit">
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
      {metric === "frequency" ? tr("Frequency", "Häufigkeit") : tr("Performance", "Leistung")}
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
      <strong>{tr("Loading", "Wird geladen")}</strong>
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
      <span>{tr("Calculating nodes, paths, and transition metrics.", "Knoten, Pfade und Übergangskennzahlen werden berechnet.")}</span>
    </div>
  );
}

function ProcessActivityNode({ data }: NodeProps<WorkbenchFlowNode>) {
  return (
    <div className="process-node">
      <Handle type="target" position={Position.Top} isConnectable={false} />
      <strong>{data.label}</strong>
      <div className="process-tooltip">
        <strong>{tr("Activity Info", "Aktivitätsdetails")}</strong>
        <strong>{data.label}</strong>
        <span><b>Events</b>{data.count.toLocaleString(localeTag())}</span>
        <span><b>{tr("Cases", "Fälle")}</b>{data.caseCount.toLocaleString(localeTag())}</span>
        {data.isStart && <em>{tr("Start activity", "Startaktivität")}</em>}
        {data.isEnd && <em>{tr("End activity", "Endaktivität")}</em>}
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
              <strong>{tr("Transition", "Übergang")}</strong>
              <span><b>{tr("From", "Von")}</b>{edgeData.sourceLabel}</span>
              <span><b>{tr("To", "Nach")}</b>{edgeData.targetLabel}</span>
              <span><b>Events</b>{edgeData.count.toLocaleString(localeTag())}</span>
              <span><b>{tr("Cases", "Fälle")}</b>{edgeData.caseCount.toLocaleString(localeTag())}</span>
              <span><b>{tr("Avg waiting", "Ø Wartezeit")}</b>{edgeData.avgWaitingLabel}</span>
              <span><b>{tr("Median waiting", "Median-Wartezeit")}</b>{edgeData.medianWaitingLabel}</span>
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
        <option value="">{tr("Select column", "Spalte auswählen")}</option>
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
        <h3>{tr("Log preview", "Log-Vorschau")}</h3>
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
        <p className="muted">{tr("No data available.", "Keine Daten verfügbar.")}</p>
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
      <h3>{tr("Top transitions", "Häufigste Übergänge")}</h3>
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
      )) : <p className="muted">{tr("No transitions available.", "Keine Übergänge verfügbar.")}</p>}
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
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString(localeTag());
}

function fourWordContext(log: LogUploadResponse): string {
  const summary = log.process_context?.summary?.replace(/^agent estimate:\s*/i, "").trim();
  if (!summary || !hasUsefulContext(log)) return tr("Context not inferred", "Kontext nicht erkannt");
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
      <h3>{tr("Request failed", "Anfrage fehlgeschlagen")}</h3>
      <p>{message}</p>
      {onRetry && <button className="ghost" onClick={() => void onRetry()} type="button">{tr("Retry", "Erneut versuchen")}</button>}
    </section>
  );
}

function readUiError(error: unknown): string {
  if (error instanceof Error) return error.message;
  return tr("Request failed.", "Anfrage fehlgeschlagen.");
}

function inputTypeLabel(inputType: LogInputDiagnosis["input_type"]): string {
  const labels: Record<LogInputDiagnosis["input_type"], [string, string]> = {
    event_log: ["Event log detected", "Event Log erkannt"],
    milestone_table: ["Milestone table detected", "Meilensteintabelle erkannt"],
    snapshot_table: ["Current-state table detected", "Aktueller Status erkannt"],
    unknown: ["Structure needs review", "Struktur muss geprüft werden"],
  };
  return tr(...labels[inputType]);
}

function defaultMilestoneName(column: string): string {
  return column
    .replace(/(?:_?(?:timestamp|datetime|date|time|at))$/i, "")
    .replace(/[_-]+/g, " ")
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .trim()
    .replace(/^./, (letter) => letter.toUpperCase()) || column;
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
