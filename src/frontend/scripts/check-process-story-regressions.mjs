import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const source = (path) => readFileSync(resolve("src", path), "utf8");
const view = source("features/process-story/ProcessStoryView.tsx");
const shell = source("features/process-story/ProcessStoryShell.tsx");
const app = source("App.tsx");
const workbench = source("workbench/WorkbenchApp.tsx");
const styles = source("styles.css");

assert(view.indexOf("const visibleEvidence = useMemo") < view.indexOf('if (state === "loading")'));
for (const state of ["loading", "empty", "degraded", "failed"]) {
  assert(view.includes(`state === "${state}"`));
}
assert(view.includes('state = "ready"'));
assert(view.includes("submitRuntimeQuery"));
assert(view.includes('for (const key of ["stage", "finding", "case", "source"]) params.delete(key)'));
assert(view.includes('window.addEventListener("popstate", syncSelection)'));
assert(view.includes('updateStorySelection("finding", findingId)'));
assert(view.includes('updateStorySelection("case", caseId)'));
assert(view.includes('updateStorySelection("source", sourceReferenceKey(reference))'));
assert(view.includes("activeFindingId: selectedFindingId"));
assert(view.includes("activeCaseId: selectedCaseId"));
assert(view.includes("process-story-suggested-questions"));
assert(view.includes("process-story-compact-error"));
assert(view.includes("Could not load this"));
assert(!view.includes("waiting for events"));
assert(!view.includes("experience=workbench&log_id="));
assert(view.includes("const hasPrimaryPath = primaryStages.length > 0"));
assert(view.includes("process-story-no-route"));
assert(view.includes("One representative route could not be confirmed"));
assert(view.indexOf("process-story-finding") < view.indexOf("process-story-branches"));
assert(view.includes('<details className="process-story-limitations">'));
assert(view.includes("Some results need extra care"));
assert(view.includes('<details className="process-story-branches">'));
assert(view.includes("some cases end here"));
assert(view.indexOf("if (index === 0)") < view.indexOf("if (stage.isStart)"));
assert(view.includes("some cases start here"));
assert(view.includes('event.timestamp ?? ""}-${index}'));
assert(shell.includes("const [location, setLocation] = useState<StoryLocation>(readStoryLocation)"));
assert(shell.includes('window.addEventListener("popstate", syncLocation)'));
assert(shell.includes("setLocation(readStoryLocation())"));
assert(shell.includes("getLog"));
assert(shell.includes("story.scope.sourceLogIds.map(getLog)"));
assert(shell.includes("Continue process story"));
assert(shell.includes("Journey mapping confirmed"));
assert(shell.includes("experience=workbench&log_id="));
assert.equal((shell.match(/Advanced analysis/g) ?? []).length, 1);
assert(app.includes('return params.get("experience") !== "story" || !params.get("journey");'));
assert(app.includes('if (!showWorkbenchExperience) return <ProcessStoryShell />'));
assert(workbench.includes('label={tr("System", "System")}'));
assert(workbench.includes('label="AI"'));
assert(shell.includes("screen: screen === \"home\" || screen === \"files\" ? screen : journeyId ? \"process\" : \"home\""));
assert(app.includes("<WorkbenchApp />"));
assert(/@media \(max-width: 1024px\)[\s\S]*?\.process-story-path\s*\{[\s\S]*?flex-direction: column;/.test(styles));

console.log("Process Story regression guards passed.");
