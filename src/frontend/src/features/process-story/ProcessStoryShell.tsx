import { useEffect, useState } from "react";
import { ChevronDown, CircleHelp, Clock3, Globe2, Plus, Settings as SettingsIcon } from "lucide-react";
import { buildJourney, getLogProcessStory, getProcessStory } from "../../api/journeys";
import { getLog, getLogProfile } from "../../api/logs";
import { getHealth, type HealthResponse } from "../../api/health";
import { getAppLocale, setAppLocale, tr, type AppLocale } from "../../locale";
import type { LogProfileResponse, LogUploadResponse } from "../../types/api";
import { MoreNavigation, StatusPill } from "../../workbench/WorkbenchUi";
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
      body: tr("Tap a signal. Traceory will show the same problem on the map.", "Hinweis anklicken. Traceory zeigt dasselbe Problem auf der Karte."),
    },
    {
      title: tr("Follow the orange path", "Dem orangen Pfad folgen"),
      body: tr("Orange shows the place to check. The pale paths are the rest of the process.", "Orange zeigt die zu prüfende Stelle. Die hellen Pfade sind der restliche Prozess."),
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
      body: tr("See your work, the first problem, and the button that opens the process.", "Arbeit, erstes Problem und die Schaltfläche zum Prozess ansehen."),
    },
    ...(hasPriorityFinding ? [{
      title: tr("Look at this problem first", "Dieses Problem zuerst ansehen"),
      body: tr("Traceory picked this from the work data. Open it to see where it happens.", "Traceory hat dies aus den Arbeitsdaten gewählt. Öffnen Sie es und sehen Sie, wo es passiert."),
    }] : []),
    {
      title: tr("Press Continue", "Weiter drücken"),
      body: tr("The Process tab shows the problems, the map, and the proof.", "Der Prozess-Tab zeigt Probleme, Karte und Nachweise."),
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
  const screen = params.get("story_screen");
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
  params.set("experience", "story");
  params.set("story_screen", nextScreen);
  window.history.pushState({}, "", `${window.location.pathname}?${params.toString()}${window.location.hash}`);
}

export function ProcessStoryShell() {
  const [locale, setLocale] = useState<AppLocale>(getAppLocale());
  const [location, setLocation] = useState<StoryLocation>(readStoryLocation);
  const [story, setStory] = useState<ProcessStoryViewModel | null>(null);
  const [storyState, setStoryState] = useState<"idle" | "loading" | "loaded" | "failed">("idle");
  const [storyError, setStoryError] = useState("");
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
        setStory(adaptProcessStory(response));
        setStoryState("loaded");
        setPriorityLoading(true);
        const prioritized = journeyId
          ? getProcessStory(journeyId, true)
          : getLogProcessStory(logId!, true);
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
  }, [journeyId, logId, retryVersion]);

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
    : `${story?.scope.sourceLogIds.length ?? 0} ${tr("source files", "Quelldateien")}`;
  function workbenchHref(nextScreen: "map" | "agent" | "cases" | "logs" | "settings" | "artifacts"): string {
    const params = new URLSearchParams({ experience: "workbench", screen: nextScreen });
    const storyParams = new URLSearchParams(window.location.search);
    if (story?.generatedLogId) params.set("log_id", story.generatedLogId);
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

  function changeLocale(nextLocale: AppLocale) {
    setAppLocale(nextLocale);
    setLocale(nextLocale);
    setRetryVersion((version) => version + 1);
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
      <aside className="nav-rail">
        <img className="brand-mark" src="/traceory-icon.png" alt="Traceory" title="Traceory" />
        {legacyNavigation ? (
          <>
            <a className="nav-item button-link" href="/?experience=workbench&screen=import">{tr("Import", "Import")}</a>
            <span className="nav-item button-link active" aria-current="page">{tr("Story", "Story")}</span>
            <a className="nav-item button-link" href={workbenchHref("map")}>{tr("Advanced", "Erweitert")}</a>
            <a className="nav-item button-link" href={workbenchHref("agent")}>{tr("Agent", "Agent")}</a>
            <a className="nav-item button-link" href={workbenchHref("cases")}>{tr("Cases", "Fälle")}</a>
          </>
        ) : (
          <>
            <button className={screen === "home" ? "nav-item active" : "nav-item"} onClick={() => navigate("home")} type="button">{tr("Home", "Start")}</button>
            <button className={screen === "process" ? "nav-item active" : "nav-item"} onClick={() => navigate("process")} type="button">{tr("Process", "Prozess")}</button>
          </>
        )}
        <MoreNavigation active={screen === "files"} legacy={legacyNavigation} onLegacyChange={changeLegacyNavigation}>
          {!legacyNavigation && (
            <>
              <button onClick={() => navigate("files")} type="button">{tr("Files and data trust", "Dateien und Datenstatus")}</button>
              <a href={workbenchHref("map")}>{tr("Advanced analysis", "Erweiterte Analyse")}</a>
              <a href={workbenchHref("cases")}>{tr("Find an item", "Vorgang suchen")}</a>
              <a href={workbenchHref("artifacts")}>{tr("Export", "Export")}</a>
              <a href={workbenchHref("settings")}>{tr("Settings", "Einstellungen")}</a>
            </>
          )}
        </MoreNavigation>
      </aside>

      <div className="workbench-main">
        <header className="workbench-header">
          <div>
            <p className="eyebrow">{tr("Story", "Story")}</p>
            <h1>Traceory</h1>
            <p className="header-file-row">
              <span>{story
                ? story.title.replace(/ process story$/i, "")
                : tr("Understand how the work flows and where it needs attention.", "Verstehen Sie den Arbeitsablauf und wo Handlungsbedarf besteht.")}</span>
            </p>
          </div>
          <div className="status-row">
            {(journeyId || logId) && (
              <a className="button-link header-new-action" href="/?experience=workbench&screen=import" title={tr("Import a new log", "Neues Log importieren")}><Plus aria-hidden="true" size={17} /><span>{tr("New analysis", "Neue Analyse")}</span></a>
            )}
            <button className="ghost header-utility-action" onClick={() => { window.location.href = workbenchHref("logs"); }} type="button"><Clock3 aria-hidden="true" size={17} /><span className="header-action-label">{tr("History", "Verlauf")}</span></button>
            <span aria-hidden="true" className="header-actions-divider" />
            <details className={`header-status-menu ${headerStatusTone}`}>
              <summary aria-label={tr(`Status: ${headerStatusLabel}`, `Status: ${headerStatusLabel}`)}><i /><span>{headerStatusLabel}</span><ChevronDown aria-hidden="true" size={15} /></summary>
              <div>
                <StatusPill label={tr("System", "System")} status={healthError ? tr("Unavailable", "Nicht verfügbar") : health ? tr("Operational", "Betriebsbereit") : tr("Checking", "Wird geprüft")} tone={healthError ? "danger" : health ? "success" : "warning"} />
                <StatusPill label="AI" status={healthError ? tr("Unavailable", "Nicht verfügbar") : !health ? tr("Checking", "Wird geprüft") : health.ai_provider === "none" ? tr("Off", "Aus") : health.ai_configured ? tr("Operational", "Betriebsbereit") : tr("Limited", "Eingeschränkt verfügbar")} tone={healthError ? "danger" : !health ? "warning" : health.ai_provider === "none" ? "neutral" : health.ai_configured ? "success" : "warning"} />
              </div>
            </details>
            <label className="language-select header-language-select">
              <span className="sr-only">{tr("Language", "Sprache")}</span>
              <Globe2 aria-hidden="true" size={17} />
              <select aria-label={tr("Language", "Sprache")} onChange={(event) => changeLocale(event.target.value as AppLocale)} value={locale}>
                <option value="en">EN</option>
                <option value="de">DE</option>
              </select>
            </label>
            <button aria-label={tr("Guide to this page", "Anleitung zu dieser Seite")} className="ghost icon-button header-guide-action" onClick={() => setTourReplay((value) => value + 1)} title={tr("Guide to this page", "Anleitung zu dieser Seite")} type="button"><CircleHelp aria-hidden="true" size={18} /></button>
            <button aria-label={tr("Settings", "Einstellungen")} className="ghost header-utility-action" onClick={() => { window.location.href = workbenchHref("settings"); }} type="button"><SettingsIcon aria-hidden="true" size={17} /><span className="header-action-label">{tr("Settings", "Einstellungen")}</span></button>
          </div>
        </header>

        <main className="workbench-content process-story-shell" id="process-story-main" tabIndex={-1}>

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
          {storyState === "loading" ? (
            <div className="process-story-screen-state" role="status">
              <span className="loading-spinner" aria-hidden="true" />
              <p>{tr("Loading your process story...", "Ihre Prozessübersicht wird geladen...")}</p>
            </div>
          ) : storyState === "failed" ? (
            <div className="process-story-screen-state" role="alert">
              <h2 id="story-home-title">{tr("This Journey could not be loaded", "Diese Journey konnte nicht geladen werden")}</h2>
              <p>{storyError}</p>
              <button className="primary-button" onClick={() => setRetryVersion((version) => version + 1)} type="button">
                {tr("Try again", "Erneut versuchen")}
              </button>
            </div>
          ) : story ? (
            <>
              <h2 id="story-home-title">{tr(story.title, story.title.replace(/ process story$/i, " Prozessübersicht"))}</h2>
              <p>{tr(story.summary, `${story.stages.length} Schritte wurden in ${story.scope.caseCount.toLocaleString("de-DE")} Vorgängen beobachtet.`)}</p>
              <div className="process-story-home-scope" aria-label={tr("Journey scope", "Journey-Umfang")}>
                <span><strong>{story.scope.caseCount.toLocaleString()}</strong>{tr(" work items", " Vorgänge")}</span>
                <span><strong>{story.scope.eventCount.toLocaleString()}</strong>{tr(" recorded events", " aufgezeichnete Ereignisse")}</span>
                <span><strong>{story.scope.sourceLogIds.length.toLocaleString()}</strong>{tr(" source files", " Quelldateien")}</span>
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
              {priorityFinding && (
                <div className="process-story-home-finding">
                  <span className="eyebrow">{tr("First issue to review", "Zuerst zu prüfender Hinweis")}</span>
                  <strong>{tr(priorityFinding.title, priorityFinding.titleDe ?? priorityFinding.title)}</strong>
                  <p>{tr(priorityFinding.observedFact, priorityFinding.observedFactDe ?? priorityFinding.observedFact)}</p>
                </div>
              )}
              <div className="process-story-screen-actions">
                <button className="primary-button" data-tour="continue-story" onClick={() => navigate("process")} type="button">
                  {tr("Continue process story", "Prozessübersicht fortsetzen")}
                </button>
              </div>
            </>
          ) : (
            <>
              <h2 id="story-home-title">{tr("Start with your work files", "Beginnen Sie mit Ihren Arbeitsdateien")}</h2>
              <p>{tr("Traceory turns confirmed spreadsheet data into a process story you can review without AI.", "Traceory erstellt aus bestätigten Tabellendaten eine Prozessübersicht, die Sie ohne KI prüfen können.")}</p>
              <a className="primary-button button-link" href="/?experience=workbench&screen=import">
                {tr("Add work files", "Arbeitsdateien hinzufügen")}
              </a>
            </>
          )}
        </section>
      )}

      {screen === "files" && (
        <section className="process-story-placeholder" aria-labelledby="story-files-title">
          <p className="eyebrow">{tr("Files", "Dateien")}</p>
          <h2 id="story-files-title">{tr("Source files", "Quelldateien")}</h2>
          {storyState === "loading" || sourceState === "loading" ? (
            <div className="process-story-screen-state" role="status">
              <span className="loading-spinner" aria-hidden="true" />
              <p>{tr("Loading Journey files...", "Journey-Dateien werden geladen...")}</p>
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
              <p>{tr("These files supplied the confirmed work data used by this Journey.", "Diese Dateien lieferten die bestätigten Arbeitsdaten für diese Journey.")}</p>
              <ul className="process-story-source-files">
                {sourceLogs.map((log) => (
                  <li key={log.log_id}>
                    <div>
                      <strong>{log.original_filename}</strong>
                      <span>{log.row_count?.toLocaleString() ?? tr("Unknown", "Unbekannt")} {tr("rows", "Zeilen")}</span>
                    </div>
                    <span className={story?.perspective.confirmedByUser || log.column_mapping ? "status-success" : "status-warning"}>
                      {story?.perspective.confirmedByUser || log.column_mapping
                        ? tr("Journey mapping confirmed", "Journey-Zuordnung bestätigt")
                        : tr("Journey mapping needs review", "Journey-Zuordnung prüfen")}
                    </span>
                    {(sourceProfiles[log.log_id]?.validation_issues.length ?? 0) > 0 && (
                      <div className="source-diagnostics">
                        {sourceProfiles[log.log_id].validation_issues.map((issue) => (
                          <article className={`source-diagnostic ${issue.severity}`} key={`${issue.code}-${issue.column ?? ""}`}>
                            <strong>{issue.message}</strong>
                            <span><b>{tr("Observed", "Beobachtet")}:</b> {issue.observed || issue.message}</span>
                            <span><b>{tr("Analysis impact", "Auswirkung auf die Analyse")}:</b> {issue.impact || tr("Review before relying on this result.", "Vor Verwendung dieses Ergebnisses prüfen.")}</span>
                            <span><b>{tr("Smallest safe correction", "Kleinste sichere Korrektur")}:</b> {issue.recovery_action || tr("Review the file mapping or upload a corrected file.", "Dateizuordnung prüfen oder eine korrigierte Datei hochladen.")}</span>
                            <small>
                              {log.original_filename}{issue.column ? ` · ${issue.column}` : ""}
                              {issue.source_row_numbers?.length ? ` · ${tr("rows", "Zeilen")} ${issue.source_row_numbers.join(", ")}` : ""}
                            </small>
                          </article>
                        ))}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
              {sourceLogs.every((log) => !(sourceProfiles[log.log_id]?.validation_issues.length)) && (
                <p className="status-success">{tr("No blocking data issues were found.", "Keine blockierenden Datenprobleme gefunden.")}</p>
              )}
              <a className="ghost button-link" href="/?experience=workbench&screen=import">
                {tr("Add or replace files", "Dateien hinzufügen oder ersetzen")}
              </a>
            </>
          ) : (
            <>
              <p>{tr("No source file is connected to this Journey yet.", "Mit dieser Journey ist noch keine Quelldatei verbunden.")}</p>
              <a className="primary-button button-link" href="/?experience=workbench&screen=import">
                {tr("Add work files", "Arbeitsdateien hinzufügen")}
              </a>
            </>
          )}
        </section>
      )}
        </main>
      </div>
      <GuidedTour
        autoOpen
        enabled={storyState === "loaded" && !building}
        onTry={screen === "home" && story ? () => startInteractiveWalkthrough(1) : undefined}
        replayToken={tourReplay}
        steps={storyTour(screen, Boolean(priorityFinding))}
        tourId={`story:${screen}`}
      />
    </div>
  );
}
