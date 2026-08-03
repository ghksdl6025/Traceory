import { useEffect, useState } from "react";
import { getHealth, type HealthResponse } from "../api/health";
import {
  checkForUpdate,
  getUpdateProgress,
  installDownloadedUpdate,
  startUpdateDownload,
  type UpdateInfo,
  type UpdateProgress,
} from "../api/settings";
import { getAppLocale, setAppLocale, tr, type AppLocale } from "../locale";
import { OnboardingGuide } from "./OnboardingGuide";
import { AgentScreen, ArtifactsScreen } from "./WorkbenchAgent";
import { CasesScreen, MapScreen, StatisticsScreen } from "./WorkbenchAnalysis";
import { ImportScreen, LogsScreen } from "./WorkbenchImport";
import { SettingsScreen, UpdateDialog } from "./WorkbenchSettings";
import { StatusPill, readUiError } from "./WorkbenchUi";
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
    const url = new URL(window.location.href);
    if (!activeLog && url.searchParams.has("log_id")) return;
    url.searchParams.set("experience", "workbench");
    url.searchParams.set("screen", screen);
    if (activeLog) url.searchParams.set("log_id", activeLog.log_id);
    window.history.replaceState(null, "", url);
  }, [activeLog?.log_id, screen]);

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
            <h1>Traceory</h1>
            <p>{activeLog?.original_filename ?? tr("Upload a CSV or XLSX event log to begin", "Laden Sie zum Start ein CSV- oder XLSX-Event-Log hoch")}</p>
          </div>
          <div className="status-row">
            <StatusPill
              label={tr("System", "System")}
              status={healthError ? tr("Unavailable", "Nicht verfügbar") : health ? tr("Operational", "Betriebsbereit") : tr("Checking", "Wird geprüft")}
              tone={healthError ? "danger" : health ? "success" : "warning"}
            />
            <StatusPill
              label="AI"
              status={healthError ? tr("Unavailable", "Nicht verfügbar") : health?.ai_configured ? tr("Operational", "Betriebsbereit") : tr("Limited", "Eingeschränkt verfügbar")}
              tone={healthError ? "danger" : health?.ai_configured ? "success" : "warning"}
            />
            {(phase === "queued" || phase === "running") && (
              <StatusPill label={tr("Analyzing", "Analyse läuft")} status={tr("In progress", "In Bearbeitung")} tone="info" />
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

        <main className={`workbench-content${screen === "import" ? " import-content" : ""}`}>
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
