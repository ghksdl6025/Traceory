import { useEffect, useRef, useState } from "react";
import { ChevronDown, CircleHelp, Clock3, FileSpreadsheet, Home, Plus, Route, Settings as SettingsIcon } from "lucide-react";
import { getHealth, type HealthResponse } from "../api/health";
import { getLogProcessStory, getProcessStory } from "../api/journeys";
import {
  checkForUpdate,
  getUpdateProgress,
  installDownloadedUpdate,
  startUpdateDownload,
  type UpdateInfo,
  type UpdateProgress,
} from "../api/settings";
import { getAppLocale, setAppLocale, tr, type AppLocale } from "../locale";
import { adaptProcessStory } from "../features/process-story/adapter";
import { presentApproval } from "../adapters/approvalAdapter";
import { OnboardingGuide } from "./OnboardingGuide";
import { AgentScreen, ArtifactsScreen } from "./WorkbenchAgent";
import { MapScreen } from "./WorkbenchAnalysis";
import { CasesScreen } from "./WorkbenchCases";
import { StatisticsScreen } from "./WorkbenchStatistics";
import { ImportScreen, LogsScreen } from "./WorkbenchImport";
import { SettingsScreen, UpdateDialog } from "./WorkbenchSettings";
import { HeaderLanguageMenu, MoreNavigation, StatusPill, readUiError } from "./WorkbenchUi";
import { useWorkbench } from "./WorkbenchProvider";
import { type ScreenId, type StoryDestinationContext } from "./workbenchTypes";
import { GuidedTour, startInteractiveWalkthrough, type GuidedTourStep } from "./GuidedTour";
import { navigateInApp } from "../navigation/appNavigation";

const legacyPrimaryScreens: ScreenId[] = ["map", "agent", "cases"];
const LEGACY_NAVIGATION_KEY = "traceory:legacy-primary-navigation";

function screenName(screen: ScreenId): string {
  const labels: Partial<Record<ScreenId, [string, string]>> = {
    import: ["New analysis", "Neue Analyse"],
    map: ["Advanced", "Erweitert"],
    statistics: ["Advanced", "Erweitert"],
    agent: ["Ask Traceory", "Traceory fragen"],
    cases: ["Work items", "Vorgänge"],
    logs: ["History", "Verlauf"],
    settings: ["Settings", "Einstellungen"],
    artifacts: ["Results", "Ergebnisse"],
  };
  const [english, german] = labels[screen] ?? ["Traceory", "Traceory"];
  return tr(english, german);
}

const ONBOARDING_STORAGE_KEY = "agentic-process-analyst:onboarding-complete";

const storySelectionKeys = ["stage", "finding", "case", "source", "context_finding", "from_story", "priority_source"];

function clearStoryContextHref(): string {
  const url = new URL(window.location.href);
  storySelectionKeys.forEach((key) => url.searchParams.delete(key));
  url.hash = "";
  return `${url.pathname}?${url.searchParams.toString()}`;
}

function workbenchTour(screen: ScreenId): GuidedTourStep[] {
  const content: Record<ScreenId, [string, string]> = {
    import: [tr("Put in your work file", "Arbeitsdatei hinzufügen"), tr("Add a file, choose three columns, and Traceory draws the process.", "Datei hinzufügen, drei Spalten wählen und Traceory zeichnet den Prozess.")],
    logs: [tr("Open old work", "Frühere Arbeit öffnen"), tr("Pick an old analysis and continue where you stopped.", "Frühere Analyse auswählen und dort weitermachen, wo Sie aufgehört haben.")],
    map: [tr("Look closer", "Genauer ansehen"), tr("Change the map, then click the part you want to inspect.", "Karte anpassen und den Teil anklicken, den Sie prüfen möchten.")],
    statistics: [tr("Compare the numbers", "Zahlen vergleichen"), tr("Choose a measure and look for the biggest difference.", "Kennzahl wählen und nach dem größten Unterschied suchen.")],
    cases: [tr("Follow one item", "Einem Vorgang folgen"), tr("Pick an item, watch its steps, and open the original row.", "Vorgang wählen, Schritte ansehen und die Originalzeile öffnen.")],
    agent: [tr("Ask a simple question", "Einfache Frage stellen"), tr("Traceory checks the evidence first, then gives an answer.", "Traceory prüft zuerst die Nachweise und gibt dann eine Antwort.")],
    artifacts: [tr("Take the result with you", "Ergebnis mitnehmen"), tr("Choose a result and save a copy to your computer.", "Ergebnis auswählen und eine Kopie auf dem Computer speichern.")],
    settings: [tr("Choose and save", "Auswählen und speichern"), tr("Pick what you want, press Save, and you are ready.", "Auswählen, Speichern drücken und fertig.")],
  };
  const [title, body] = content[screen];
  const pageStep = { title, body };
  if (screen === "import") return [pageStep];
  if (screen === "map") return [
    {
      selector: '[data-tour="advanced-scope"]',
      title: tr("Start with the current scope", "Mit dem aktuellen Umfang beginnen"),
      body: tr("This count tells you which work items every map, route, statistic, and replay currently includes.", "Diese Zahl zeigt, welche Vorgänge Karte, Routen, Kennzahlen und Wiedergabe aktuell enthalten."),
    },
    {
      selector: '[data-tour="advanced-metric"]',
      title: tr("Change what the map emphasizes", "Kartenschwerpunkt ändern"),
      body: tr("Frequency shows the common flow. Waiting time brings longer waits forward.", "Häufigkeit zeigt den typischen Ablauf. Wartezeit hebt längere Wartezeiten hervor."),
    },
    {
      selector: '[data-tour="advanced-map"]',
      title: tr("The map adjusts itself", "Die Karte passt sich selbst an"),
      body: tr("Choose a route, item, or activity and Traceory fits the relevant path. Use 0 only when you want to reset the view.", "Wählen Sie Route, Vorgang oder Aktivität. Traceory passt den passenden Pfad ein. Mit 0 setzen Sie die Ansicht zurück."),
    },
    {
      selector: '[data-tour="advanced-reel"]',
      title: tr("Keep the same scope while changing views", "Ansicht wechseln, Umfang behalten"),
      body: tr("Routes, replay, statistics, and items all use the same filtered work. Drag the handle when you need more room.", "Routen, Wiedergabe, Kennzahlen und Vorgänge verwenden denselben Filterumfang. Ziehen Sie den Griff, wenn Sie mehr Platz brauchen."),
    },
    {
      selector: '[data-tour="advanced-replay"]',
      title: tr("Replay all filtered work", "Alle gefilterten Vorgänge wiedergeben"),
      body: tr("Replay animates the current set of work items. Hover or focus a row to preview its path; click it to keep the highlight. Neither action changes the filter.", "Die Wiedergabe animiert den aktuellen Vorgangsumfang. Zeigen oder fokussieren Sie eine Zeile für eine Pfadvorschau; klicken Sie zum Fixieren. Der Filter bleibt unverändert."),
    },
  ];
  return [
    pageStep,
    {
      title: tr("The top buttons are always here", "Die oberen Schaltflächen bleiben hier"),
      body: tr("Check the lights, start something new, or press ? for help.", "Lichter prüfen, etwas Neues starten oder ? für Hilfe drücken.")
    },
  ];
}

function storyContextBackHref(logId: string, journeyId: string | null, params: URLSearchParams): string {
  const target = new URLSearchParams({ screen: "process" });
  target.set(journeyId ? "journey" : "log_id", journeyId ?? logId);
  for (const key of ["stage", "finding", "case", "source", "context_finding"]) {
    const value = params.get(key);
    if (value) target.set(key, value);
  }
  return `/?${target.toString()}`;
}

export function WorkbenchApp() {
  const { screen, setScreen, imported, phase, activeLog, activeRun, approval, approvalStatus } = useWorkbench();
  const [locale, setLocale] = useState<AppLocale>(getAppLocale);
  const screenLabel = screenName(screen);
  const headerTitle = screen === "logs"
    ? tr("Recent analyses", "Letzte Analysen")
    : screen === "settings"
      ? tr("Settings", "Einstellungen")
      : activeLog?.original_filename ?? tr("New analysis", "Neue Analyse");
  const headerDescription = screen === "logs"
    ? tr("Open recent work and continue where you stopped", "Letzte Arbeit öffnen und dort weitermachen")
    : screen === "settings"
      ? tr("Choose language, optional AI, data, and updates", "Sprache, optionale KI, Daten und Updates auswählen")
    : activeLog
      ? tr("Your work file and its evidence", "Ihre Arbeitsdatei und ihre Nachweise")
      : tr("Add a CSV or XLSX work file to begin", "Fügen Sie zum Start eine CSV- oder XLSX-Arbeitsdatei hinzu");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState(false);
  const [updateInfo, setUpdateInfo] = useState<UpdateInfo | null>(null);
  const [updateProgress, setUpdateProgress] = useState<UpdateProgress | null>(null);
  const [showUpdate, setShowUpdate] = useState(false);
  const [tourReplay, setTourReplay] = useState<{ screen: ScreenId; token: number } | null>(null);
  const [showOnboarding, setShowOnboarding] = useState(
    () => window.localStorage.getItem(ONBOARDING_STORAGE_KEY) !== "true",
  );
  const journeyId = new URLSearchParams(window.location.search).get("journey");
  const [storyContext, setStoryContext] = useState<StoryDestinationContext | null>(null);
  const [legacyNavigation, setLegacyNavigation] = useState(
    () => window.localStorage.getItem(LEGACY_NAVIGATION_KEY) === "true",
  );
  const mainRef = useRef<HTMLElement>(null);
  const previousScreenRef = useRef(screen);
  const storyHref = (storyScreen: "home" | "process" | "files") => activeLog
    ? `/?${journeyId ? `journey=${encodeURIComponent(journeyId)}` : `log_id=${encodeURIComponent(activeLog.log_id)}`}&screen=${storyScreen}`
    : null;
  const processHref = activeLog
    ? storyContext && storyContext.status !== "invalid"
      ? storyContext.backHref
      : storyHref("process")
    : null;
  const headerStatusTone = healthError ? "danger" : !health || (health.ai_provider !== "none" && !health.ai_configured) ? "warning" : "success";
  const headerStatusLabel = healthError ? tr("Needs attention", "Prüfung nötig") : !health ? tr("Checking", "Wird geprüft") : health.ai_provider !== "none" && !health.ai_configured ? tr("Limited", "Eingeschränkt") : tr("Ready", "Bereit");
  const approvalPresentation = presentApproval(approval, approvalStatus);

  function finishOnboarding() {
    window.localStorage.setItem(ONBOARDING_STORAGE_KEY, "true");
    setShowOnboarding(false);
  }

  function changeLocale(nextLocale: AppLocale) {
    setAppLocale(nextLocale);
    setLocale(nextLocale);
  }

  function openStory(nextScreen: "home" | "process" | "files") {
    const href = storyHref(nextScreen);
    if (href) navigateInApp(href);
  }

  function changeLegacyNavigation(enabled: boolean) {
    window.localStorage.setItem(LEGACY_NAVIGATION_KEY, String(enabled));
    setLegacyNavigation(enabled);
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
    if (previousScreenRef.current !== screen) mainRef.current?.focus();
    previousScreenRef.current = screen;
  }, [screen]);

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
    const params = new URLSearchParams(window.location.search);
    if (!activeLog || params.get("from_story") !== "1") {
      setStoryContext(null);
      return;
    }

    let current = true;
    const backHref = storyContextBackHref(activeLog.log_id, journeyId, params);
    const clearHref = clearStoryContextHref();
    setStoryContext({ status: "loading", backHref, clearHref });
    const wantsAiPriority = params.get("priority_source") === "ai";
    const request = journeyId
      ? getProcessStory(journeyId, wantsAiPriority)
      : getLogProcessStory(activeLog.log_id, wantsAiPriority);
    request.then((response) => {
      if (!current) return;
      const story = adaptProcessStory(response);
      const findingId = params.get("context_finding") ?? params.get("finding");
      const finding = findingId ? story.findings.find((item) => item.findingId === findingId) : undefined;
      const caseId = params.get("case");
      const stageId = params.get("stage");
      const stage = stageId ? story.stages.find((item) => item.stageId === stageId) : undefined;
      const sourceKey = params.get("source");
      const source = sourceKey && finding
        ? finding.evidenceRefs.find((item) => `${item.source_log_id ?? ""}:${item.source_row_number ?? ""}` === sourceKey)
        : undefined;
      const invalid = Boolean(
        (!findingId && !stageId)
        || (findingId && !finding)
        || (caseId && (!finding || !finding.affectedCaseIds.includes(caseId)))
        || (sourceKey && (!finding || !source))
        || (stageId && (!stage || (finding && !finding.stageIds.includes(stageId))))
        || (params.has("finding") && params.has("context_finding") && params.get("finding") !== params.get("context_finding")),
      );
      setStoryContext(invalid ? { status: "invalid", backHref, clearHref } : {
        status: "valid",
        backHref,
        clearHref,
        findingId: finding?.findingId,
        findingType: finding?.findingType,
        findingTitle: finding ? tr(finding.title, finding.titleDe ?? finding.title) : undefined,
        affectedCount: finding?.affectedCaseCount,
        populationCount: finding ? story.scope.caseCount : undefined,
        affectedCaseIds: finding?.affectedCaseIds,
        stageLabels: finding?.stageIds.map((id) => story.stages.find((item) => item.stageId === id)?.label).filter((label): label is string => Boolean(label)),
        stageLabel: stage?.label,
        caseId: caseId ?? source?.case_id ?? undefined,
        sourceLabel: source?.label,
        prioritySource: finding?.findingId === story.priorityFindingId ? story.priority.source : undefined,
        algorithmVersion: response.provenance.finding_algorithm_version,
        metricDefinition: finding?.findingType === "long_wait"
          ? tr("Waiting time between the two selected steps", "Wartezeit zwischen den beiden ausgewählten Schritten")
          : finding?.findingType === "rework"
            ? tr("Work items that repeat or return to the selected step", "Vorgänge, die den ausgewählten Schritt wiederholen oder zu ihm zurückkehren")
            : undefined,
        thresholdSource: finding?.comparison
          ? tr(`${finding.comparison.reviewThresholdSeconds.toLocaleString()}-second statistical review threshold`, `${finding.comparison.reviewThresholdSeconds.toLocaleString()} Sekunden statistische Prüfschwelle`)
          : tr("No separate threshold", "Keine separate Schwelle"),
        exclusions: finding?.limitations,
        analysis: finding?.comparison ?? undefined,
        scope: { startAt: story.scope.startAt, endAt: story.scope.endAt },
        evidenceRefs: finding?.evidenceRefs,
      });
    }).catch(() => {
      if (current) setStoryContext({ status: "invalid", backHref, clearHref });
    });
    return () => { current = false; };
  }, [activeLog?.log_id, journeyId]);

  useEffect(() => {
    const url = new URL(window.location.href);
    if (!activeLog && url.searchParams.has("log_id")) return;
    url.searchParams.delete("experience");
    url.searchParams.delete("story_screen");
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
    <div className={`workbench-shell${screen === "map" && !legacyNavigation ? " is-map-workspace" : ""}${legacyNavigation ? " is-legacy-navigation" : ""}`}>
      <a className="skip-link" href="#workbench-main">{tr("Skip to main content", "Zum Hauptinhalt springen")}</a>
      <nav aria-label={tr("Primary navigation", "Hauptnavigation")} className="nav-rail">
        <div className="brand-lockup">
          <img className="brand-mark" src="/traceory-icon.png" alt="" />
          <span>Traceory</span>
        </div>
        {legacyNavigation ? (
          <>
            <button className={screen === "import" ? "nav-item active" : "nav-item"} onClick={() => setScreen("import")} type="button">{screenName("import")}</button>
            {processHref ? <a className="nav-item button-link" href={processHref}>{tr("Overview", "Übersicht")}</a> : <button className="nav-item" disabled type="button">{tr("Overview", "Übersicht")}</button>}
            {legacyPrimaryScreens.map((id) => (
              <button
                className={screen === id || (id === "map" && screen === "statistics") ? "nav-item active" : "nav-item"}
                disabled={!imported}
                key={id}
                onClick={() => setScreen(id)}
                type="button"
              >
                {screenName(id)}
              </button>
            ))}
          </>
        ) : (
          <>
            {storyHref("home") ? <button aria-label={tr("Home", "Start")} className="nav-item" onClick={() => openStory("home")} type="button"><Home aria-hidden="true" size={19} /><span>{tr("Home", "Start")}</span></button> : <button aria-label={tr("Home", "Start")} className={screen === "import" ? "nav-item active" : "nav-item"} onClick={() => setScreen("import")} type="button"><Home aria-hidden="true" size={19} /><span>{tr("Home", "Start")}</span></button>}
            {processHref ? <button aria-label={tr("Process", "Prozess")} className="nav-item" onClick={() => navigateInApp(processHref)} type="button"><Route aria-hidden="true" size={19} /><span>{tr("Process", "Prozess")}</span></button> : <button aria-describedby="process-nav-help" aria-label={tr("Process", "Prozess")} className="nav-item" disabled title={tr("Add a work file first", "Fügen Sie zuerst eine Arbeitsdatei hinzu")} type="button"><Route aria-hidden="true" size={19} /><span>{tr("Process", "Prozess")}</span></button>}
            <span className="sr-only" id="process-nav-help">{tr("Add a work file to open the process.", "Fügen Sie eine Arbeitsdatei hinzu, um den Prozess zu öffnen.")}</span>
            <div className="nav-section-label">{tr("More", "Mehr")}</div>
            {storyHref("files") ? <button aria-label={tr("Files and data", "Dateien und Daten")} className="nav-item" onClick={() => openStory("files")} type="button"><FileSpreadsheet aria-hidden="true" size={19} /><span>{tr("Files & data", "Dateien & Daten")}</span></button> : <button aria-label={tr("Files and data", "Dateien und Daten")} className="nav-item" disabled title={tr("Add a work file first", "Fügen Sie zuerst eine Arbeitsdatei hinzu")} type="button"><FileSpreadsheet aria-hidden="true" size={19} /><span>{tr("Files & data", "Dateien & Daten")}</span></button>}
          </>
        )}
        <MoreNavigation
          active={!legacyNavigation && ["map", "statistics", "cases", "agent", "artifacts"].includes(screen)}
          legacy={legacyNavigation}
          onLegacyChange={changeLegacyNavigation}
        >
          {!legacyNavigation && (
            <>
              <button disabled={!imported} onClick={() => setScreen("map")} type="button">{tr("Advanced analysis", "Erweiterte Analyse")}</button>
              <button disabled={!imported} onClick={() => setScreen("cases")} type="button">{tr("Find a work item", "Vorgang suchen")}</button>
              <button disabled={!imported} onClick={() => setScreen("agent")} type="button">{tr("Ask Traceory", "Traceory fragen")}</button>
              <button disabled={!activeRun} onClick={() => setScreen("artifacts")} title={tr("Open saved results", "Gespeicherte Ergebnisse öffnen")} type="button">{tr("Results", "Ergebnisse")}</button>
            </>
          )}
        </MoreNavigation>
      </nav>

      <div className="workbench-main">
        <header className="workbench-header">
          <div>
            {!(["logs", "settings"] as ScreenId[]).includes(screen) && <p className="eyebrow">{screenLabel}</p>}
            <h1>{headerTitle}</h1>
            <p className="header-file-row">
              <span>{headerDescription}</span>
            </p>
          </div>
          <div className="status-row">
            {(phase === "queued" || phase === "running") && (
              <StatusPill label={tr("Analyzing", "Analyse läuft")} status={tr("In progress", "In Bearbeitung")} tone="info" />
            )}
            {updateInfo?.update_available && (
              <button className="ghost icon-button" onClick={() => setShowUpdate(true)} type="button">
                {tr(`Update ${updateInfo.latest_version}`, `Update ${updateInfo.latest_version}`)}
              </button>
            )}
            {activeRun?.approval_id && approvalPresentation.kind !== "unavailable" && (
              <span className={`pill approval-${approvalPresentation.tone}`}>{approvalPresentation.statusLabel}</span>
            )}
            {activeLog && screen !== "import" && (
              <button aria-label={tr("Start a new analysis", "Neue Analyse starten")} className="header-new-action" onClick={() => setScreen("import")} title={tr("Start a new analysis", "Neue Analyse starten")} type="button"><Plus aria-hidden="true" size={17} /><span>{tr("New analysis", "Neue Analyse")}</span></button>
            )}
            <button aria-current={screen === "logs" ? "page" : undefined} aria-label={tr("History", "Verlauf")} className={`ghost header-utility-action${screen === "logs" ? " active" : ""}`} onClick={() => setScreen("logs")} title={tr("History", "Verlauf")} type="button"><Clock3 aria-hidden="true" size={17} /><span className="header-action-label">{tr("History", "Verlauf")}</span></button>
            <span aria-hidden="true" className="header-actions-divider" />
            <details className={`header-status-menu ${headerStatusTone}`}>
              <summary aria-label={tr(`Status: ${headerStatusLabel}`, `Status: ${headerStatusLabel}`)}><i /><span>{headerStatusLabel}</span><ChevronDown aria-hidden="true" size={15} /></summary>
              <div>
                <StatusPill label={tr("System", "System")} status={healthError ? tr("Unavailable", "Nicht verfügbar") : health ? tr("Operational", "Betriebsbereit") : tr("Checking", "Wird geprüft")} tone={healthError ? "danger" : health ? "success" : "warning"} />
                <StatusPill label="AI" status={healthError ? tr("Unavailable", "Nicht verfügbar") : !health ? tr("Checking", "Wird geprüft") : health.ai_provider === "none" ? tr("Off", "Aus") : health.ai_configured ? tr("Operational", "Betriebsbereit") : tr("Limited", "Eingeschränkt verfügbar")} tone={healthError ? "danger" : !health ? "warning" : health.ai_provider === "none" ? "neutral" : health.ai_configured ? "success" : "warning"} />
              </div>
            </details>
            <HeaderLanguageMenu locale={locale} onChange={changeLocale} />
            <button aria-label={tr("Guide to this page", "Anleitung zu dieser Seite")} className="ghost icon-button header-guide-action" onClick={() => setTourReplay((current) => ({ screen, token: (current?.token ?? 0) + 1 }))} title={tr("Guide to this page", "Anleitung zu dieser Seite")} type="button"><CircleHelp aria-hidden="true" size={18} /></button>
            <button aria-current={screen === "settings" ? "page" : undefined} aria-label={tr("Settings", "Einstellungen")} className={`ghost icon-button header-guide-action${screen === "settings" ? " active" : ""}`} onClick={() => setScreen("settings")} title={tr("Settings", "Einstellungen")} type="button"><SettingsIcon aria-hidden="true" size={18} /></button>
          </div>
        </header>

        <main className={`workbench-content${screen === "import" ? " import-content" : ""}${screen === "logs" ? " history-content" : ""}${screen === "map" && storyContext ? " map-context-content" : ""}${screen === "cases" && storyContext?.status === "valid" && storyContext.findingId ? " cohort-content" : ""}`} id="workbench-main" ref={mainRef} tabIndex={-1}>
          {storyContext && !(["import", "logs", "settings"] as ScreenId[]).includes(screen) && (
            <section aria-label={tr("Selected problem", "Ausgewähltes Problem")} className={`story-context-bar ${storyContext.status}`} aria-live="polite">
              <a href={storyContext.backHref}>{tr("← Process", "← Prozess")}</a>
              {storyContext.status === "loading" ? (
                <span>{tr("Restoring the selected Story context…", "Ausgewählten Story-Kontext wiederherstellen…")}</span>
              ) : storyContext.status === "invalid" ? (
                <strong>{tr("This Story context is no longer available.", "Dieser Story-Kontext ist nicht mehr verfügbar.")}</strong>
              ) : (
                <div className="story-context-summary">
                  <span className="story-context-label">{screen === "cases" ? tr("Affected items", "Betroffene Vorgänge") : tr("Selected problem", "Ausgewähltes Problem")}</span>
                  <strong>{storyContext.findingTitle ?? storyContext.stageLabel}</strong>
                  {storyContext.affectedCount != null && <span>{storyContext.affectedCount.toLocaleString()} {tr("affected items", "betroffene Vorgänge")}</span>}
                  {storyContext.caseId && <span>{tr("Item", "Vorgang")}: {storyContext.caseId}</span>}
                </div>
              )}
              <a href={storyContext.clearHref}>{screen === "cases" ? tr("Show all items", "Alle Vorgänge anzeigen") : tr("Remove highlight", "Hervorhebung entfernen")}</a>
            </section>
          )}
          {screen === "import" && <ImportScreen />}
          {screen === "logs" && <LogsScreen />}
          {screen === "map" && <MapScreen storyContext={storyContext?.status === "valid" ? storyContext : undefined} />}
          {screen === "statistics" && <StatisticsScreen />}
          {screen === "cases" && <CasesScreen storyContext={storyContext?.status === "valid" ? storyContext : undefined} />}
          {screen === "agent" && <AgentScreen />}
          {screen === "artifacts" && <ArtifactsScreen />}
          {screen === "settings" && (
            <SettingsScreen
              locale={locale}
              onCheckUpdate={refreshUpdate}
              onLocaleChange={changeLocale}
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
          onFinish={finishOnboarding}
          onSaved={refreshHealth}
        />
      )}
      <GuidedTour
        autoOpen={false}
        enabled={!showOnboarding && !showUpdate}
        onTry={screen === "import" ? () => startInteractiveWalkthrough(0) : undefined}
        replayToken={tourReplay?.screen === screen ? tourReplay.token : 0}
        steps={workbenchTour(screen)}
        tourId={`workbench:${screen}`}
      />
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
