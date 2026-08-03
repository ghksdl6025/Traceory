import { useEffect, useState } from "react";
import { buildJourney, getProcessStory } from "../../api/journeys";
import { getLog } from "../../api/logs";
import { tr } from "../../locale";
import type { LogUploadResponse } from "../../types/api";
import { adaptProcessStory, type ProcessStoryViewModel } from "./adapter";
import { ProcessStoryView } from "./ProcessStoryView";

type StoryScreen = "home" | "process" | "files";

type StoryLocation = {
  screen: StoryScreen;
  journeyId: string | null;
};

type PendingJourneyBuild = {
  sourceLogIds: string[];
  suggestionIds: string[];
  steps: import("../../types/api").JourneyStep[];
};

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
  return {
    screen: screen === "home" || screen === "files" ? screen : journeyId ? "process" : "home",
    journeyId,
  };
}

function updateStoryScreen(nextScreen: StoryScreen): void {
  const params = new URLSearchParams(window.location.search);
  params.set("experience", "story");
  params.set("story_screen", nextScreen);
  window.history.pushState({}, "", `${window.location.pathname}?${params.toString()}${window.location.hash}`);
}

export function ProcessStoryShell() {
  const [location, setLocation] = useState<StoryLocation>(readStoryLocation);
  const [story, setStory] = useState<ProcessStoryViewModel | null>(null);
  const [storyState, setStoryState] = useState<"idle" | "loading" | "loaded" | "failed">("idle");
  const [storyError, setStoryError] = useState("");
  const [building, setBuilding] = useState(false);
  const [sourceLogs, setSourceLogs] = useState<LogUploadResponse[]>([]);
  const [sourceState, setSourceState] = useState<"idle" | "loading" | "loaded" | "failed">("idle");
  const [retryVersion, setRetryVersion] = useState(0);
  const { screen, journeyId } = location;

  useEffect(() => {
    const syncLocation = () => setLocation(readStoryLocation());
    window.addEventListener("popstate", syncLocation);
    return () => window.removeEventListener("popstate", syncLocation);
  }, []);

  useEffect(() => {
    if (!journeyId) {
      setStory(null);
      setStoryState("idle");
      setStoryError("");
      return;
    }

    let current = true;
    setStoryState("loading");
    setStoryError("");
    const build = pendingBuild(journeyId);
    if (build) {
      setBuilding(true);
      buildJourney(journeyId, build)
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
    getProcessStory(journeyId)
      .then((response) => {
        if (!current) return;
        setStory(adaptProcessStory(response));
        setStoryState("loaded");
      })
      .catch((error: unknown) => {
        if (!current) return;
        setStory(null);
        setStoryError(error instanceof Error ? error.message : tr("The process story could not be loaded.", "Die Prozessübersicht konnte nicht geladen werden."));
        setStoryState("failed");
      });

    return () => { current = false; };
  }, [journeyId, retryVersion]);

  useEffect(() => {
    if (screen !== "files" || !story?.scope.sourceLogIds.length) {
      setSourceLogs([]);
      setSourceState("idle");
      return;
    }

    let current = true;
    setSourceState("loading");
    Promise.all(story.scope.sourceLogIds.map(getLog))
      .then((logs) => {
        if (!current) return;
        setSourceLogs(logs);
        setSourceState("loaded");
      })
      .catch(() => {
        if (!current) return;
        setSourceLogs([]);
        setSourceState("failed");
      });

    return () => { current = false; };
  }, [screen, story]);

  function navigate(nextScreen: StoryScreen) {
    updateStoryScreen(nextScreen);
    setLocation(readStoryLocation());
  }

  const priorityFinding = story?.findings.find((finding) => finding.findingId === story.priorityFindingId);
  const advancedHref = story
    ? `/?experience=workbench&log_id=${encodeURIComponent(story.generatedLogId)}&screen=map`
    : "/?experience=workbench&screen=import";

  return (
    <main className="process-story-shell">
      <header className="process-story-shell-header">
        <div>
          <p className="eyebrow">Traceory</p>
          <h1>{tr("Understand how your work moves", "Verstehen Sie, wie Ihre Arbeit abläuft")}</h1>
        </div>
        <nav aria-label={tr("Process Story navigation", "Navigation der Prozessübersicht")} className="process-story-nav">
          {(["home", "process", "files"] as const).map((item) => (
            <button
              aria-current={screen === item ? "page" : undefined}
              className={screen === item ? "active" : "ghost"}
              key={item}
              onClick={() => navigate(item)}
              type="button"
            >
              {item === "home" ? tr("Home", "Start") : item === "process" ? tr("Process", "Prozess") : tr("Files", "Dateien")}
            </button>
          ))}
          <a className="ghost" href={advancedHref}>
            {tr("Advanced analysis", "Erweiterte Analyse")}
          </a>
        </nav>
      </header>

      {screen === "process" && (
        <ProcessStoryView
          errorMessage={storyError}
          loadingMessage={building ? "Connecting the confirmed files and preparing the process story." : undefined}
          onRetry={() => setRetryVersion((version) => version + 1)}
          state={
            !journeyId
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
              <h2 id="story-home-title">{story.title}</h2>
              <p>{story.summary}</p>
              <div className="process-story-home-scope" aria-label={tr("Journey scope", "Journey-Umfang")}>
                <span><strong>{story.scope.caseCount.toLocaleString()}</strong>{tr(" work items", " Vorgänge")}</span>
                <span><strong>{story.scope.eventCount.toLocaleString()}</strong>{tr(" recorded events", " aufgezeichnete Ereignisse")}</span>
                <span><strong>{story.scope.sourceLogIds.length.toLocaleString()}</strong>{tr(" source files", " Quelldateien")}</span>
              </div>
              {priorityFinding && (
                <div className="process-story-home-finding">
                  <span className="eyebrow">{tr("First issue to review", "Zuerst zu prüfender Hinweis")}</span>
                  <strong>{priorityFinding.title}</strong>
                  <p>{priorityFinding.observedFact}</p>
                </div>
              )}
              <div className="process-story-screen-actions">
                <button className="primary-button" onClick={() => navigate("process")} type="button">
                  {tr("Continue process story", "Prozessübersicht fortsetzen")}
                </button>
                <button className="ghost" onClick={() => navigate("files")} type="button">
                  {tr("Review source files", "Quelldateien prüfen")}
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
                  </li>
                ))}
              </ul>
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
  );
}
