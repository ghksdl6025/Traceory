import { useEffect, useState } from "react";
import { getProcessStory } from "../../api/journeys";
import { adaptProcessStory, type ProcessStoryViewModel } from "./adapter";
import { ProcessStoryView } from "./ProcessStoryView";

type StoryScreen = "home" | "process" | "files";

function readStoryScreen(): StoryScreen {
  const screen = new URLSearchParams(window.location.search).get("story_screen");
  return screen === "home" || screen === "files" ? screen : "process";
}

function readJourneyId(): string | null {
  return new URLSearchParams(window.location.search).get("journey");
}

function updateStoryScreen(nextScreen: StoryScreen): void {
  const params = new URLSearchParams(window.location.search);
  params.set("experience", "story");
  params.set("story_screen", nextScreen);
  window.history.pushState({}, "", `${window.location.pathname}?${params.toString()}${window.location.hash}`);
}

export function ProcessStoryShell() {
  const [screen, setScreen] = useState<StoryScreen>(readStoryScreen);
  const [journeyId, setJourneyId] = useState<string | null>(readJourneyId);
  const [story, setStory] = useState<ProcessStoryViewModel | null>(null);
  const [storyState, setStoryState] = useState<"idle" | "loading" | "loaded" | "failed">("idle");
  const [storyError, setStoryError] = useState("");
  const [retryVersion, setRetryVersion] = useState(0);

  useEffect(() => {
    const syncScreen = () => {
      const nextScreen = readStoryScreen();
      const nextJourneyId = readJourneyId();
      setScreen(nextScreen);
      setJourneyId(nextJourneyId);
      setStory(null);
      setStoryError("");
      setStoryState(nextScreen === "process" && nextJourneyId ? "loading" : "idle");
    };
    window.addEventListener("popstate", syncScreen);
    return () => window.removeEventListener("popstate", syncScreen);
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
        setStoryError(error instanceof Error ? error.message : "The process story could not be loaded.");
        setStoryState("failed");
      });

    return () => { current = false; };
  }, [journeyId, retryVersion, screen]);

  function navigate(nextScreen: StoryScreen) {
    updateStoryScreen(nextScreen);
    if (nextScreen === "process" && journeyId) {
      setStory(null);
      setStoryError("");
      setStoryState("loading");
    }
    setScreen(nextScreen);
  }

  return (
    <main className="process-story-shell">
      <header className="process-story-shell-header">
        <div>
          <p className="eyebrow">Traceory preview</p>
          <h1>Understand how your work moves</h1>
        </div>
        <nav aria-label="Process Story navigation" className="process-story-nav">
          {(["home", "process", "files"] as const).map((item) => (
            <button
              aria-current={screen === item ? "page" : undefined}
              className={screen === item ? "active" : "ghost"}
              key={item}
              onClick={() => navigate(item)}
              type="button"
            >
              {item === "home" ? "Home" : item === "process" ? "Process" : "Files"}
            </button>
          ))}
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
          <p className="eyebrow">Home</p>
          <h2 id="story-home-title">Your process story starts with connected work files</h2>
          <p>This preview shows the simpler Process Story layout. Your current Workbench remains available when this preview is not selected.</p>
        </section>
      )}
      {screen === "files" && (
        <section className="process-story-placeholder" aria-labelledby="story-files-title">
          <p className="eyebrow">Files</p>
          <h2 id="story-files-title">Files will appear here</h2>
          <p>This preview does not load files yet. The Process screen uses the selected Journey when its ID is present in the URL.</p>
        </section>
      )}
    </main>
  );
}
