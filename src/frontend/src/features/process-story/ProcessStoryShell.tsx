import { useEffect, useState } from "react";
import { getProcessStory } from "../../api/journeys";
import { tr } from "../../locale";
import { adaptProcessStory, type ProcessStoryViewModel } from "./adapter";
import { ProcessStoryView } from "./ProcessStoryView";

type StoryScreen = "home" | "process" | "files";

type StoryLocation = {
  screen: StoryScreen;
  journeyId: string | null;
};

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
  const [retryVersion, setRetryVersion] = useState(0);
  const { screen, journeyId } = location;

  useEffect(() => {
    const syncLocation = () => setLocation(readStoryLocation());
    window.addEventListener("popstate", syncLocation);
    return () => window.removeEventListener("popstate", syncLocation);
  }, []);

  useEffect(() => {
    if (screen !== "process" || !journeyId) {
      setStory(null);
      setStoryState("idle");
      setStoryError("");
      return;
    }

    let current = true;
    setStoryState("loading");
    setStoryError("");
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
  }, [journeyId, retryVersion, screen]);

  function navigate(nextScreen: StoryScreen) {
    updateStoryScreen(nextScreen);
    setLocation(readStoryLocation());
  }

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
          <a className="ghost" href="/?experience=workbench&screen=import">
            {tr("Advanced", "Erweitert")}
          </a>
        </nav>
      </header>

      {screen === "process" && (
        <ProcessStoryView
          errorMessage={storyError}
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
          <h2 id="story-home-title">{tr("Your process story starts with connected work files", "Ihre Prozessübersicht beginnt mit verbundenen Arbeitsdateien")}</h2>
          <p>{tr("Start with your files. Traceory will turn confirmed work data into a process story.", "Beginnen Sie mit Ihren Dateien. Traceory erstellt aus bestätigten Arbeitsdaten eine Prozessübersicht.")}</p>
          <a className="primary-button button-link" href="/?experience=workbench&screen=import">
            {tr("Add work files", "Arbeitsdateien hinzufügen")}
          </a>
        </section>
      )}
      {screen === "files" && (
        <section className="process-story-placeholder" aria-labelledby="story-files-title">
          <p className="eyebrow">{tr("Files", "Dateien")}</p>
          <h2 id="story-files-title">{tr("Files will appear here", "Dateien werden hier angezeigt")}</h2>
          <p>{tr("Add or review files in Advanced. The Process screen uses the selected Journey when its ID is present in the URL.", "Fügen Sie Dateien unter Erweitert hinzu oder prüfen Sie sie dort. Die Prozessansicht verwendet die ausgewählte Journey aus der URL.")}</p>
          <a className="primary-button button-link" href="/?experience=workbench&screen=import">
            {tr("Open files", "Dateien öffnen")}
          </a>
        </section>
      )}
    </main>
  );
}
