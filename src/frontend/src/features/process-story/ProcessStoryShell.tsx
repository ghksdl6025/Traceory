import { useEffect, useState } from "react";
import { processStoryFixtureViewModel } from "./fixture";
import { ProcessStoryView } from "./ProcessStoryView";

type StoryScreen = "home" | "process" | "files";

function readStoryScreen(): StoryScreen {
  const screen = new URLSearchParams(window.location.search).get("story_screen");
  return screen === "home" || screen === "files" ? screen : "process";
}

function updateStoryScreen(nextScreen: StoryScreen): void {
  const params = new URLSearchParams(window.location.search);
  params.set("experience", "story");
  params.set("story_screen", nextScreen);
  window.history.pushState({}, "", `${window.location.pathname}?${params.toString()}${window.location.hash}`);
}

export function ProcessStoryShell() {
  const [screen, setScreen] = useState<StoryScreen>(readStoryScreen);

  useEffect(() => {
    const syncScreen = () => setScreen(readStoryScreen());
    window.addEventListener("popstate", syncScreen);
    return () => window.removeEventListener("popstate", syncScreen);
  }, []);

  function navigate(nextScreen: StoryScreen) {
    updateStoryScreen(nextScreen);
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

      {screen === "process" && <ProcessStoryView story={processStoryFixtureViewModel} />}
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
          <p>This preview does not load files yet. The next connection phase will use the selected Journey and its existing work files.</p>
        </section>
      )}
    </main>
  );
}
