import { useEffect, useRef, useState } from "react";
import { ChevronDown, CircleHelp, Clock3, FileSpreadsheet, Home, Plus, Route, Settings as SettingsIcon } from "lucide-react";
import { buildJourney, getLogProcessStory, getProcessStory } from "../../api/journeys";
import { getLog, getLogProfile } from "../../api/logs";
import { getHealth, type HealthResponse } from "../../api/health";
import { getAppLocale, setAppLocale, tr, type AppLocale } from "../../locale";
import { readRunIdFromUrl } from "../../navigation/runUrl";
import { rememberLastOpenedLog } from "../../navigation/recentAnalysis";
import { navigateInApp } from "../../navigation/appNavigation";
import type { LogProfileResponse, LogUploadResponse } from "../../types/api";
import { HeaderLanguageMenu, inputTypeLabel, MoreNavigation, StatusPill } from "../../workbench/WorkbenchUi";
import { GuidedTour, startInteractiveWalkthrough, type GuidedTourStep } from "../../workbench/GuidedTour";
import { adaptProcessStory, type ProcessStoryViewModel } from "./adapter";
import { ProcessStoryView } from "./ProcessStoryView";

type StoryScreen = "home" | "process" | "files";

type StoryLocation = {
  screen: StoryScreen;
  journeyId: string | null;
  logId: string | null;
};

type PendingJourneyBuild = {
  sourceLogIds: string[];
  suggestionIds: string[];
  steps: import("../../types/api").JourneyStep[];
};

const LEGACY_NAVIGATION_KEY = "traceory:legacy-primary-navigation";

function storyTour(screen: StoryScreen, hasPriorityFinding: boolean): GuidedTourStep[] {
  if (screen === "process") return [
    {
      title: tr("Pick one problem", "Ein Problem auswählen"),
      body: tr("Click a problem to see it on the map.", "Klicken Sie ein Problem an, um es auf der Karte zu sehen."),
    },
    {
      title: tr("Follow the orange path", "Dem orangen Pfad folgen"),
      body: tr("Orange shows where to look. Pale paths show the rest.", "Orange zeigt die auffällige Stelle. Helle Pfade zeigen den Rest."),
    },
    {
      title: tr("Open the affected items", "Betroffene Vorgänge öffnen"),
      body: tr("Pick one item to see what happened, step by step, back to the source row.", "Einen Vorgang wählen und Schritt für Schritt bis zur Quellzeile ansehen."),
    },
  ];
  if (screen === "files") return [
    {
      title: tr("Check the file", "Datei prüfen"),
      body: tr("Make sure the file and its three important columns are correct.", "Prüfen Sie, ob Datei und die drei wichtigen Spalten stimmen."),
    },
    {
      title: tr("Go back to the source", "Zur Quelle zurückgehen"),
      body: tr("Every result can lead you back to the work item and source row.", "Jedes Ergebnis führt zurück zum Vorgang und zur Quellzeile."),
    },
  ];
  return [
    {
      title: tr("Start here", "Hier starten"),
      body: hasPriorityFinding
        ? tr("See your work and the first issue to review.", "Sehen Sie Ihre Abläufe und den ersten zu prüfenden Hinweis.")
        : tr("Confirm the file summary, then open the process overview.", "Bestätigen Sie die Dateiübersicht und öffnen Sie dann die Prozessübersicht."),
    },
    ...(hasPriorityFinding ? [{
      title: tr("Look at this problem first", "Dieses Problem zuerst ansehen"),
      body: tr("Traceory picked this from the work data. Open it to see where it happens.", "Traceory hat dies aus den Arbeitsdaten gewählt. Öffnen Sie es und sehen Sie, wo es passiert."),
    }] : []),
    {
      title: hasPriorityFinding ? tr("Open the issue", "Hinweis öffnen") : tr("Open the overview", "Übersicht öffnen"),
      body: hasPriorityFinding
        ? tr("See the issue, map, and evidence.", "Sehen Sie Hinweis, Karte und Belege.")
        : tr("See the process summary and the longest observed wait.", "Sehen Sie die Prozessübersicht und die längste beobachtete Wartezeit."),
    },
  ];
}

function pendingBuild(journeyId: string): PendingJourneyBuild | null {
  try {
    const value = sessionStorage.getItem(`traceory:pending-build:${journeyId}`);
    return value ? JSON.parse(value) : null;
  } catch {
    return null;
  }
}

function readStoryLocation(): StoryLocation {
  const params = new URLSearchParams(window.location.search);
  const screen = params.get("screen") ?? params.get("story_screen");
  const journeyId = params.get("journey");
  const logId = params.get("log_id");
  return {
    screen: screen === "home" || screen === "files" ? screen : journeyId || logId ? "process" : "home",
    journeyId,
    logId,
  };
}

function updateStoryScreen(nextScreen: StoryScreen): void {
  const params = new URLSearchParams(window.location.search);
  params.delete("experience");
  params.delete("story_screen");
  params.set("screen", nextScreen);
  navigateInApp(`${window.location.pathname}?${params.toString()}${window.location.hash}`);
}

function formatReceiptDate(value: string | null, locale: AppLocale): string {
  if (!value) return tr("Unknown", "Unbekannt");
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString(locale === "de" ? "de-DE" : "en-US", { dateStyle: "medium" });
}

function formatReceiptNumber(value: number, locale: AppLocale): string {
  return value.toLocaleString(locale === "de" ? "de-DE" : "en-US");
}

export function ProcessStoryShell() {
  const [locale, setLocale] = useState<AppLocale>(getAppLocale());
  const [location, setLocation] = useState<StoryLocation>(readStoryLocation);
  const [story, setStory] = useState<ProcessStoryViewModel | null>(null);
  const [storyState, setStoryState] = useState<"idle" | "loading" | "loaded" | "failed">("idle");
  const [storyError, setStoryError] = useState("");
  const [initialLog, setInitialLog] = useState<LogUploadResponse | null>(null);
  const [priorityLoading, setPriorityLoading] = useState(false);
  const [building, setBuilding] = useState(false);
  const [sourceLogs, setSourceLogs] = useState<LogUploadResponse[]>([]);
  const [sourceProfiles, setSourceProfiles] = useState<Record<string, LogProfileResponse>>({});
  const [sourceState, setSourceState] = useState<"idle" | "loading" | "loaded" | "failed">("idle");
  const [retryVersion, setRetryVersion] = useState(0);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState(false);
  const [tourReplay, setTourReplay] = useState(0);
  const [legacyNavigation, setLegacyNavigation] = useState(
    () => window.localStorage.getItem(LEGACY_NAVIGATION_KEY) === "true",
  );
  const { screen, journeyId, logId } = location;
  const mainRef = useRef<HTMLElement>(null);
  const previousScreenRef = useRef(screen);

  useEffect(() => {
    if (!logId) {
      setInitialLog(null);
      return;
    }
    let current = true;
    void getLog(logId)
      .then((log) => {
        if (current) setInitialLog(log);
      })
      .catch(() => {
        if (current) setInitialLog(null);
      });
    return () => { current = false; };
  }, [logId, retryVersion]);

  useEffect(() => {
    if (previousScreenRef.current !== screen) {
      mainRef.current?.scrollTo({ top: 0 });
      mainRef.current?.focus();
    }
    previousScreenRef.current = screen;
  }, [screen]);

  useEffect(() => {
    getHealth().then((nextHealth) => {
      setHealth(nextHealth);
      setHealthError(false);
    }).catch(() => setHealthError(true));
  }, []);

  useEffect(() => {
    const syncLocation = () => setLocation(readStoryLocation());
    window.addEventListener("popstate", syncLocation);
    return () => window.removeEventListener("popstate", syncLocation);
  }, []);

  useEffect(() => {
    if (!journeyId && !logId) {
      setStory(null);
      setStoryState("idle");
      setStoryError("");
      setPriorityLoading(false);
      return;
    }

    let current = true;
    setStoryState("loading");
    setStoryError("");
    setPriorityLoading(false);
    const build = journeyId ? pendingBuild(journeyId) : null;
    if (build) {
      setBuilding(true);
      buildJourney(journeyId!, build)
        .then(() => {
          if (!current) return;
          sessionStorage.removeItem(`traceory:pending-build:${journeyId}`);
          setRetryVersion((version) => version + 1);
        })
        .catch((error: unknown) => {
          if (!current) return;
          setStory(null);
          setStoryError(error instanceof Error ? error.message : "The process story could not be built.");
          setStoryState("failed");
          setBuilding(false);
        });
      return () => { current = false; };
    }
    setBuilding(false);
    (journeyId ? getProcessStory(journeyId) : getLogProcessStory(logId!))
      .then((response) => {
        if (!current) return;
        if (logId) rememberLastOpenedLog(logId);
        setStory(adaptProcessStory(response));
        setStoryState("loaded");
        setPriorityLoading(true);
        const prioritized = journeyId
          ? getProcessStory(journeyId, true, locale)
          : getLogProcessStory(logId!, true, locale);
        void prioritized
          .then((priorityResponse) => {
            if (current) setStory(adaptProcessStory(priorityResponse));
          })
          .catch(() => undefined)
          .finally(() => {
            if (current) setPriorityLoading(false);
          });
      })
      .catch((error: unknown) => {
        if (!current) return;
        setStory(null);
        setStoryError(error instanceof Error ? error.message : tr("The process story could not be loaded.", "Die Prozessübersicht konnte nicht geladen werden."));
        setStoryState("failed");
      });

    return () => { current = false; };
  }, [journeyId, locale, logId, retryVersion]);

  useEffect(() => {
    if ((screen !== "home" && screen !== "files") || !story?.scope.sourceLogIds.length) {
      setSourceLogs([]);
      setSourceState("idle");
      return;
    }

    let current = true;
    setSourceState("loading");
    Promise.all(story.scope.sourceLogIds.map(async (sourceLogId) => ({
      log: await getLog(sourceLogId),
      profile: await getLogProfile(sourceLogId),
    })))
      .then((sources) => {
        if (!current) return;
        setSourceLogs(sources.map((source) => source.log));
        setSourceProfiles(Object.fromEntries(sources.map((source) => [source.log.log_id, source.profile])));
        setSourceState("loaded");
      })
      .catch(() => {
        if (!current) return;
        setSourceLogs([]);
        setSourceProfiles({});
        setSourceState("failed");
      });

    return () => { current = false; };
  }, [screen, story]);

  function navigate(nextScreen: StoryScreen) {
    updateStoryScreen(nextScreen);
    setLocation(readStoryLocation());
  }

  const priorityFinding = story?.findings.find((finding) => finding.findingId === story.priorityFindingId);
  const sourceMappingConfirmed = Boolean(story?.perspective.confirmedByUser)
    || (sourceLogs.length > 0 && sourceLogs.every((log) => Boolean(log.column_mapping)));
  const sourceSummary = sourceLogs.length === 1
    ? sourceLogs[0].original_filename
    : initialLog?.original_filename
      ?? `${story?.scope.sourceLogIds.length ?? 0} ${tr("source files", "Quelldateien")}`;
  const storyName = story?.title.replace(/ process story$/i, "")
    ?? initialLog?.original_filename.replace(/\.[^.]+$/, "")
    ?? tr("Analysis", "Analyse");
  const receiptPeriod = story?.scope.startAt || story?.scope.endAt
    ? `${formatReceiptDate(story.scope.startAt, locale)} – ${formatReceiptDate(story.scope.endAt, locale)}`
    : tr("Dates unavailable", "Zeitraum nicht verfügbar");
  const sourceRowCount = sourceLogs.reduce((total, log) => total + (log.row_count ?? 0), 0);
  const sourceIssueCount = Object.values(sourceProfiles)
    .flatMap((profile) => profile.validation_issues)
    .filter((issue) => issue.severity === "warning" || issue.severity === "error").length;
  const receiptMapping = sourceLogs.length === 1 ? sourceLogs[0].column_mapping : null;
  const mappingPlaceholder = sourceState !== "loaded"
    ? tr("Checking…", "Wird geprüft…")
    : sourceLogs.length > 1
      ? tr("Different for each file", "Je Datei unterschiedlich")
      : tr("Not available", "Nicht verfügbar");
  function workbenchHref(nextScreen: "map" | "agent" | "cases" | "logs" | "settings" | "artifacts"): string {
    const params = new URLSearchParams({ screen: nextScreen });
    const storyParams = new URLSearchParams(window.location.search);
    if (story?.generatedLogId) params.set("log_id", story.generatedLogId);
    const currentRunId = readRunIdFromUrl();
    if (currentRunId) params.set("run_id", currentRunId);
    if (journeyId) params.set("journey", journeyId);
    for (const key of ["stage", "finding", "case", "source", "context_finding"]) {
      const value = storyParams.get(key);
      if (value) params.set(key, value);
    }
    if (["stage", "finding", "case", "source"].some((key) => storyParams.has(key))) {
      params.set("from_story", "1");
      if (story) params.set("priority_source", story.priority.source);
    }
    return `/?${params.toString()}`;
  }

  function openWorkbench(nextScreen: "map" | "agent" | "cases" | "logs" | "settings" | "artifacts" | "import") {
    const href = nextScreen === "import" ? "/?screen=import" : workbenchHref(nextScreen);
    navigateInApp(href);
  }

  function changeLocale(nextLocale: AppLocale) {
    setAppLocale(nextLocale);
    setLocale(nextLocale);
  }

  function changeLegacyNavigation(enabled: boolean) {
    window.localStorage.setItem(LEGACY_NAVIGATION_KEY, String(enabled));
    setLegacyNavigation(enabled);
  }

  const headerStatusTone = healthError ? "danger" : !health || (health.ai_provider !== "none" && !health.ai_configured) ? "warning" : "success";
  const headerStatusLabel = healthError
    ? tr("Needs attention", "Prüfung nötig")
    : !health
      ? tr("Checking", "Wird geprüft")
      : health.ai_provider !== "none" && !health.ai_configured
        ? tr("Limited", "Eingeschränkt")
        : tr("Ready", "Bereit");

  return (
    <div className="workbench-shell">
      <a className="skip-link" href="#process-story-main">{tr("Skip to process story", "Zur Prozessübersicht springen")}</a>
      <nav aria-label={tr("Primary navigation", "Hauptnavigation")} className="nav-rail">
        <div className="brand-lockup">
          <img className="brand-mark" src="/traceory-icon.png" alt="" />
          <span>Traceory</span>
        </div>
        {legacyNavigation ? (
          <>
            <a className="nav-item button-link" href="/?screen=import">{tr("Import", "Import")}</a>
            <span className="nav-item button-link active" aria-current="page">{tr("Story", "Story")}</span>
            <a className="nav-item button-link" href={workbenchHref("map")}>{tr("Advanced", "Erweitert")}</a>
            <a className="nav-item button-link" href={workbenchHref("agent")}>{tr("Agent", "Agent")}</a>
            <a className="nav-item button-link" href={workbenchHref("cases")}>{tr("Items", "Vorgänge")}</a>
          </>
        ) : (
          <>
            <button className={screen === "home" ? "nav-item active" : "nav-item"} onClick={() => navigate("home")} type="button"><Home aria-hidden="true" size={19} /><span>{tr("Home", "Start")}</span></button>
            <button className={screen === "process" ? "nav-item active" : "nav-item"} onClick={() => navigate("process")} type="button"><Route aria-hidden="true" size={19} /><span>{tr("Process", "Prozess")}</span></button>
            <div className="nav-section-label">{tr("More", "Mehr")}</div>
            <button className={screen === "files" ? "nav-item active" : "nav-item"} onClick={() => navigate("files")} type="button"><FileSpreadsheet aria-hidden="true" size={19} /><span>{tr("Files & data", "Dateien & Daten")}</span></button>
          </>
        )}
        <MoreNavigation active={false} legacy={legacyNavigation} onLegacyChange={changeLegacyNavigation}>
          {!legacyNavigation && (
            <>
              <button onClick={() => openWorkbench("map")} type="button">{tr("Advanced analysis", "Erweiterte Analyse")}</button>
              <button onClick={() => openWorkbench("cases")} type="button">{tr("Find a work item", "Vorgang suchen")}</button>
              <button onClick={() => openWorkbench("agent")} type="button">{tr("Ask Traceory", "Traceory fragen")}</button>
              <button onClick={() => openWorkbench("artifacts")} type="button">{tr("Results", "Ergebnisse")}</button>
            </>
          )}
        </MoreNavigation>
      </nav>

      <div className="workbench-main">
        <header className="workbench-header">
          <div>
            <p className="eyebrow">{tr("Story", "Story")}</p>
            <h1>{storyName}</h1>
            <p className="header-file-row">
              <span>{tr("Problem, evidence, and the next useful action", "Problem, Nachweise und der nächste sinnvolle Schritt")}</span>
            </p>
          </div>
          <div className="status-row">
            {(journeyId || logId) && (
              <button className="header-new-action" onClick={() => openWorkbench("import")} title={tr("Start a new analysis", "Neue Analyse starten")} type="button"><Plus aria-hidden="true" size={17} /><span>{tr("New analysis", "Neue Analyse")}</span></button>
            )}
            <button aria-label={tr("History", "Verlauf")} className="ghost header-utility-action" onClick={() => openWorkbench("logs")} title={tr("History", "Verlauf")} type="button"><Clock3 aria-hidden="true" size={17} /><span className="header-action-label">{tr("History", "Verlauf")}</span></button>
            <span aria-hidden="true" className="header-actions-divider" />
            <details className={`header-status-menu ${headerStatusTone}`}>
              <summary aria-label={tr(`Status: ${headerStatusLabel}`, `Status: ${headerStatusLabel}`)}><i /><span>{headerStatusLabel}</span><ChevronDown aria-hidden="true" size={15} /></summary>
              <div>
                <StatusPill label={tr("System", "System")} status={healthError ? tr("Unavailable", "Nicht verfügbar") : health ? tr("Operational", "Betriebsbereit") : tr("Checking", "Wird geprüft")} tone={healthError ? "danger" : health ? "success" : "warning"} />
                <StatusPill label="AI" status={healthError ? tr("Unavailable", "Nicht verfügbar") : !health ? tr("Checking", "Wird geprüft") : health.ai_provider === "none" ? tr("Off", "Aus") : health.ai_configured ? tr("Operational", "Betriebsbereit") : tr("Limited", "Eingeschränkt verfügbar")} tone={healthError ? "danger" : !health ? "warning" : health.ai_provider === "none" ? "neutral" : health.ai_configured ? "success" : "warning"} />
              </div>
            </details>
            <HeaderLanguageMenu locale={locale} onChange={changeLocale} />
            <button aria-label={tr("Guide to this page", "Anleitung zu dieser Seite")} className="ghost icon-button header-guide-action" onClick={() => setTourReplay((value) => value + 1)} title={tr("Guide to this page", "Anleitung zu dieser Seite")} type="button"><CircleHelp aria-hidden="true" size={18} /></button>
            <button aria-label={tr("Settings", "Einstellungen")} className="ghost icon-button header-guide-action" onClick={() => openWorkbench("settings")} title={tr("Settings", "Einstellungen")} type="button"><SettingsIcon aria-hidden="true" size={18} /></button>
          </div>
        </header>

        <main className="workbench-content process-story-shell" id="process-story-main" ref={mainRef} tabIndex={-1}>

      {screen === "process" && (
        <ProcessStoryView
          errorMessage={storyError}
          loadingMessage={building ? "Connecting the confirmed files and preparing the process story." : undefined}
          priorityLoading={priorityLoading}
          onRetry={() => setRetryVersion((version) => version + 1)}
          state={
            !journeyId && !logId
              ? "empty"
              : storyState === "loading" || storyState === "idle"
                ? "loading"
                : storyState === "failed"
                  ? "failed"
                  : story?.lifecycleStatus === "degraded"
                    ? "degraded"
                    : "ready"
          }
          story={story ?? undefined}
        />
      )}

      {screen === "home" && (
        <section className="process-story-placeholder" aria-labelledby="story-home-title">
          <p className="eyebrow">{tr("Home", "Start")}</p>
          {storyState === "loading" && !initialLog ? (
            <div className="process-story-screen-state" role="status">
              <span className="loading-spinner" aria-hidden="true" />
              <p>{tr("Loading your process story...", "Ihre Prozessübersicht wird geladen...")}</p>
            </div>
          ) : storyState === "failed" && !initialLog ? (
            <div className="process-story-screen-state" role="alert">
              <h2 id="story-home-title">{tr("This Journey could not be loaded", "Diese Journey konnte nicht geladen werden")}</h2>
              <p>{storyError}</p>
              <button className="primary-button" onClick={() => setRetryVersion((version) => version + 1)} type="button">
                {tr("Try again", "Erneut versuchen")}
              </button>
            </div>
          ) : story ? (
            <>
              <h2 id="story-home-title">{tr(`${storyName} is ready`, `${storyName} ist bereit`)}</h2>
              <p>{priorityFinding
                ? tr("Check what Traceory read before opening the first issue.", "Prüfen Sie, was Traceory gelesen hat, bevor Sie den ersten Hinweis öffnen.")
                : tr("Check what Traceory read before opening the process overview.", "Prüfen Sie, was Traceory gelesen hat, bevor Sie die Prozessübersicht öffnen.")}</p>
              {priorityFinding && (
                <div className="process-story-home-finding">
                  <span className="eyebrow">{tr("Check this first", "Zuerst prüfen")}</span>
                  <strong>{tr(priorityFinding.title, priorityFinding.titleDe ?? priorityFinding.title)}</strong>
                  <p>{tr(priorityFinding.observedFact, priorityFinding.observedFactDe ?? priorityFinding.observedFact)}</p>
                </div>
              )}
              <div className="process-story-home-scope" aria-label={tr("Analysis summary", "Übersicht der Analyse")}>
                <span><small>{tr("Work items", "Vorgänge")}</small><strong>{formatReceiptNumber(story.scope.caseCount, locale)}</strong></span>
                <span><small>{tr("Recorded steps", "Aufgezeichnete Schritte")}</small><strong>{formatReceiptNumber(story.scope.eventCount, locale)}</strong></span>
                <span><small>{tr("Period", "Zeitraum")}</small><strong>{receiptPeriod}</strong></span>
              </div>
              <button className="process-story-home-source ghost" onClick={() => navigate("files")} type="button">
                <span>{tr("Data source", "Datenquelle")}:</span>
                <strong>{sourceSummary}</strong>
                <span className={sourceMappingConfirmed ? "status-success" : "status-warning"}>
                  {sourceMappingConfirmed
                    ? tr("Mapping confirmed", "Zuordnung bestätigt")
                  : tr("Review mapping", "Zuordnung prüfen")}
                </span>
              </button>
              <details className="process-story-home-mapping">
                <summary>{tr("How Traceory read the file", "So hat Traceory die Datei gelesen")}</summary>
                <dl>
                  <div><dt>{tr("Work item ID", "Vorgangs-ID")}</dt><dd>{receiptMapping?.case_id_column ?? mappingPlaceholder}</dd></div>
                  <div><dt>{tr("What happened", "Was passiert ist")}</dt><dd>{receiptMapping?.activity_column ?? mappingPlaceholder}</dd></div>
                  <div><dt>{tr("When it happened", "Zeitpunkt")}</dt><dd>{receiptMapping?.timestamp_column ?? mappingPlaceholder}</dd></div>
                  <div><dt>{tr("Source rows", "Quellzeilen")}</dt><dd>{sourceState === "loaded" ? formatReceiptNumber(sourceRowCount, locale) : tr("Checking…", "Wird geprüft…")}</dd></div>
                  <div><dt>{tr("Data check", "Datenprüfung")}</dt><dd>{sourceState === "failed" ? tr("Could not check", "Prüfung nicht möglich") : sourceState !== "loaded" ? tr("Checking…", "Wird geprüft…") : sourceIssueCount > 0 ? tr(`${sourceIssueCount} items need review`, `${sourceIssueCount} Hinweise prüfen`) : tr("No blocking issues found", "Keine blockierenden Probleme")}</dd></div>
                </dl>
              </details>
              <div className="process-story-screen-actions">
                <button className="primary-button" data-tour="continue-story" onClick={() => navigate("process")} type="button">
                  {priorityFinding
                    ? tr("Review first issue", "Ersten Hinweis prüfen")
                    : tr("Open process overview", "Prozessübersicht öffnen")}
                </button>
              </div>
            </>
          ) : initialLog ? (
            <>
              <h2 id="story-home-title">{tr(`${storyName} is ready`, `${storyName} ist bereit`)}</h2>
              <p>{initialLog.process_context?.summary || tr(
                "Your file is ready. Traceory is checking its recorded steps in the background.",
                "Ihre Datei ist bereit. Traceory prüft die aufgezeichneten Schritte im Hintergrund.",
              )}</p>
              <div className="process-story-home-scope" aria-label={tr("File summary", "Dateiübersicht")}>
                <span><small>{tr("Source rows", "Quellzeilen")}</small><strong>{formatReceiptNumber(initialLog.row_count ?? 0, locale)}</strong></span>
                <span><small>{tr("Columns", "Spalten")}</small><strong>{formatReceiptNumber(initialLog.columns.length, locale)}</strong></span>
                <span><small>{tr("Process check", "Prozessprüfung")}</small><strong>{storyState === "failed" ? tr("Needs retry", "Erneut versuchen") : tr("In progress", "Läuft")}</strong></span>
              </div>
              <div className="process-story-screen-state" role={storyState === "failed" ? "alert" : "status"}>
                {storyState !== "failed" && <span className="loading-spinner" aria-hidden="true" />}
                <p>{storyState === "failed"
                  ? tr("The file is available, but the process check did not finish. Try it again.", "Die Datei ist verfügbar, aber die Prozessprüfung wurde nicht abgeschlossen. Versuchen Sie es erneut.")
                  : tr("Finding waits, repeated work, and outcomes now. You can keep reading while this finishes.", "Wartezeiten, Nacharbeit und Ergebnisse werden jetzt ermittelt. Sie können währenddessen weiterlesen.")}</p>
                {storyState === "failed" && (
                  <button className="primary-button" onClick={() => setRetryVersion((version) => version + 1)} type="button">
                    {tr("Try process check again", "Prozessprüfung erneut versuchen")}
                  </button>
                )}
              </div>
            </>
          ) : (
            <>
              <h2 id="story-home-title">{tr("Start with your work files", "Beginnen Sie mit Ihren Arbeitsdateien")}</h2>
              <p>{tr("Traceory finds problems in confirmed spreadsheet data. AI is optional.", "Traceory findet Probleme in bestätigten Tabellendaten. KI ist optional.")}</p>
              <button className="primary-button" onClick={() => openWorkbench("import")} type="button">
                {tr("Add work files", "Arbeitsdateien hinzufügen")}
              </button>
            </>
          )}
        </section>
      )}

      {screen === "files" && (
        <section className="process-story-placeholder process-story-files" aria-labelledby="story-files-title">
          <p className="eyebrow">{tr("Files and data trust", "Dateien und Datenstatus")}</p>
          <h2 id="story-files-title">{tr("Check the data behind this analysis", "Daten hinter dieser Analyse prüfen")}</h2>
          {storyState === "loading" || sourceState === "loading" ? (
            <div className="process-story-screen-state" role="status">
              <span className="loading-spinner" aria-hidden="true" />
              <p>{tr("Loading files...", "Dateien werden geladen...")}</p>
            </div>
          ) : storyState === "failed" || sourceState === "failed" ? (
            <div className="process-story-screen-state" role="alert">
              <p>{tr("The source files could not be loaded. Your Process Story is unchanged.", "Die Quelldateien konnten nicht geladen werden. Ihre Prozessübersicht bleibt unverändert.")}</p>
              <button className="primary-button" onClick={() => setRetryVersion((version) => version + 1)} type="button">
                {tr("Try again", "Erneut versuchen")}
              </button>
            </div>
          ) : sourceLogs.length ? (
            <>
              <p>{tr("Review the source, column mapping, and anything that may affect the result.", "Prüfen Sie Quelle, Spaltenzuordnung und Hinweise, die das Ergebnis beeinflussen können.")}</p>
              <section className={`files-trust-summary ${sourceIssueCount > 0 ? "warning" : "ready"}`} aria-label={tr("Data trust summary", "Zusammenfassung des Datenstatus")}>
                <div>
                  <p className="eyebrow">{sourceIssueCount > 0 ? tr("Review needed", "Prüfung nötig") : tr("Ready to use", "Einsatzbereit")}</p>
                  <strong>{sourceIssueCount > 0 ? tr(`${sourceIssueCount} data items need review`, `${sourceIssueCount} Datenhinweise prüfen`) : tr("No blocking data issues found", "Keine blockierenden Datenprobleme")}</strong>
                </div>
                <dl>
                  <div><dt>{tr("Files", "Dateien")}</dt><dd>{formatReceiptNumber(sourceLogs.length, locale)}</dd></div>
                  <div><dt>{tr("Source rows", "Quellzeilen")}</dt><dd>{formatReceiptNumber(sourceRowCount, locale)}</dd></div>
                  <div><dt>{tr("Period", "Zeitraum")}</dt><dd>{receiptPeriod}</dd></div>
                </dl>
              </section>
              <ul className="process-story-source-files">
                {sourceLogs.map((log) => {
                  const profile = sourceProfiles[log.log_id];
                  const issues = profile?.validation_issues ?? [];
                  const mapping = log.column_mapping;
                  const mappingConfirmed = Boolean(story?.perspective.confirmedByUser || mapping);
                  return (
                  <li className="source-file-ticket" key={log.log_id}>
                    <header>
                      <div>
                        <p className="eyebrow">{tr("Source file", "Quelldatei")}</p>
                        <strong>{log.original_filename}</strong>
                      </div>
                      <span className={mappingConfirmed ? "status-success" : "status-warning"}>
                        {mappingConfirmed ? tr("Columns confirmed", "Spalten bestätigt") : tr("Check columns", "Spalten prüfen")}
                      </span>
                    </header>
                    <div className="source-file-metrics">
                      <span><small>{tr("Rows", "Zeilen")}</small><strong>{log.row_count != null ? formatReceiptNumber(log.row_count, locale) : tr("Unknown", "Unbekannt")}</strong></span>
                      <span><small>{tr("Columns", "Spalten")}</small><strong>{formatReceiptNumber(log.columns.length, locale)}</strong></span>
                      <span><small>{tr("Data type", "Datentyp")}</small><strong>{profile ? inputTypeLabel(profile.input_diagnosis.input_type) : tr("Checking…", "Wird geprüft…")}</strong></span>
                    </div>
                    <details className="source-file-mapping">
                      <summary>{tr("Column mapping", "Spaltenzuordnung")}</summary>
                      <dl>
                        <div><dt>{tr("Work item ID", "Vorgangs-ID")}</dt><dd>{mapping?.case_id_column ?? tr("Not confirmed", "Nicht bestätigt")}</dd></div>
                        <div><dt>{tr("What happened", "Was passiert ist")}</dt><dd>{mapping?.activity_column ?? tr("Not confirmed", "Nicht bestätigt")}</dd></div>
                        <div><dt>{tr("When it happened", "Zeitpunkt")}</dt><dd>{mapping?.timestamp_column ?? tr("Not confirmed", "Nicht bestätigt")}</dd></div>
                      </dl>
                    </details>
                    {issues.length > 0 && (
                      <div className="source-diagnostics">
                        {issues.map((issue) => (
                          <article className={`source-diagnostic ${issue.severity}`} key={`${issue.code}-${issue.column ?? ""}`}>
                            <strong>{issue.message}</strong>
                            <span><b>{tr("Observed", "Beobachtet")}:</b> {issue.observed || issue.message}</span>
                            <span><b>{tr("Why it matters", "Warum das wichtig ist")}:</b> {issue.impact || tr("Check this before using the result.", "Prüfen Sie dies, bevor Sie das Ergebnis verwenden.")}</span>
                            <span><b>{tr("What to do", "Was zu tun ist")}:</b> {issue.recovery_action || tr("Check the columns or upload a corrected file.", "Prüfen Sie die Spalten oder laden Sie eine korrigierte Datei hoch.")}</span>
                            <small>
                              {log.original_filename}{issue.column ? ` · ${issue.column}` : ""}
                              {issue.source_row_numbers?.length ? ` · ${tr("rows", "Zeilen")} ${issue.source_row_numbers.join(", ")}` : ""}
                            </small>
                          </article>
                        ))}
                      </div>
                    )}
                  </li>
                )})}
              </ul>
              <button className="ghost" onClick={() => openWorkbench("import")} type="button">
                {tr("Add or replace files", "Dateien hinzufügen oder ersetzen")}
              </button>
            </>
          ) : (
            <>
              <p>{tr("No source file is connected to this Journey yet.", "Mit dieser Journey ist noch keine Quelldatei verbunden.")}</p>
              <button className="primary-button" onClick={() => openWorkbench("import")} type="button">
                {tr("Add work files", "Arbeitsdateien hinzufügen")}
              </button>
            </>
          )}
        </section>
      )}
        </main>
      </div>
      <GuidedTour
        autoOpen={false}
        enabled={storyState === "loaded" && !building}
        onTry={screen === "home" && story ? () => startInteractiveWalkthrough(1) : undefined}
        replayToken={tourReplay}
        steps={storyTour(screen, Boolean(priorityFinding))}
        tourId={`story:${screen}`}
      />
    </div>
  );
}
