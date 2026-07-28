import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const source = (path) => readFileSync(resolve("src", path), "utf8");
const view = source("features/process-story/ProcessStoryView.tsx");
const shell = source("features/process-story/ProcessStoryShell.tsx");
const app = source("App.tsx");

assert(view.indexOf("const visibleEvidence = useMemo") < view.indexOf('if (state === "loading")'));
for (const state of ["loading", "empty", "degraded", "failed"]) {
  assert(view.includes(`state === "${state}"`));
}
assert(view.includes('state = "ready"'));
assert(view.includes("submitRuntimeQuery"));
assert(view.includes("experience=workbench&log_id="));
assert(view.includes("some cases end here"));
assert(view.includes('event.timestamp ?? ""}-${index}'));
assert(shell.includes("const [location, setLocation] = useState<StoryLocation>(readStoryLocation)"));
assert(shell.includes('window.addEventListener("popstate", syncLocation)'));
assert(shell.includes("setLocation(readStoryLocation())"));
assert(shell.includes('href="/?experience=workbench&screen=import"'));
assert(app.includes('function isWorkbenchExperience()'));
assert(app.includes('if (!showWorkbenchExperience) return <ProcessStoryShell />'));
assert(shell.includes("screen: screen === \"home\" || screen === \"files\" ? screen : journeyId ? \"process\" : \"home\""));
assert(app.includes("<WorkbenchApp />"));

console.log("Process Story regression guards passed.");
