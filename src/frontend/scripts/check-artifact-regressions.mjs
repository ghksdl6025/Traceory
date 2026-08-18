import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const source = (path) => readFileSync(new URL(`../src/${path}`, import.meta.url), "utf8");
const types = source("types/api.ts");
const adapter = source("adapters/artifactAdapter.ts");
const agent = source("workbench/WorkbenchAgent.tsx");
const provider = [
  source("workbench/WorkbenchProvider.tsx"),
  source("workbench/useWorkbenchRuntime.ts"),
].join("\n");
const storyShell = source("features/process-story/ProcessStoryShell.tsx");
const client = source("api/client.ts");
const artifactScreen = agent.slice(agent.indexOf("export function ArtifactsScreen"), agent.indexOf("function RightAgentPanel"));

assert(types.includes("export type RunArtifactKind ="));
for (const kind of ["trace_jsonl", "trace_csv", "summary_csv", "visualization_png", "result_json", "other"]) {
  assert(types.includes(`| "${kind}"`) || types.includes(`= "${kind}"`));
}
assert(types.includes("kind: RunArtifactKind"));
assert(types.includes('export type RunArtifactsStatus = "available" | "empty"'));
assert(types.includes("status: RunArtifactsStatus"));

for (const helper of ["presentArtifact", "groupArtifacts", "summarizeArtifacts", "formatArtifactDate"]) {
  assert(adapter.includes(`export function ${helper}`));
}
for (const group of ["trace", "summary", "report", "visualization", "diagnostics", "other"]) {
  assert(adapter.includes(`"${group}"`));
}
assert(adapter.includes("Machine-readable step-by-step trace in JSON Lines format."));
assert(adapter.includes("Maschinenlesbares schrittweises Protokoll im JSON-Lines-Format."));
assert(adapter.includes("relative_path.localeCompare"));

for (const forbidden of ["analysis_input.csv", "run.json", "result.json", "artifacts.json"]) {
  assert(!agent.includes(forbidden), `Legacy artifact UI branch: ${forbidden}`);
}
assert(artifactScreen.includes('title={tr("Results", "Ergebnisse")}'));
assert(artifactScreen.includes("Generated audit files"));
assert(artifactScreen.includes("presentRunOutcome(activeRun)"));
assert(artifactScreen.includes("groupArtifacts(artifacts)"));
assert(artifactScreen.includes("Source-row evidence remains available under Work items."));
assert(artifactScreen.includes('tr("Download", "Herunterladen")'));
assert(artifactScreen.includes("artifactUrl(artifact.run_id, artifact.artifact_id)"));
assert(!artifactScreen.includes("<span>{artifact.relative_path}"));
assert(!artifactScreen.includes('tr("Open",'));
for (const forbidden of ["dangerouslySetInnerHTML", "iframe", "<object", "<embed", "relative_path)"]) {
  assert(!artifactScreen.includes(forbidden), `Unsafe artifact rendering: ${forbidden}`);
}

for (const state of ["!activeRun", 'artifactsStatus === "loading"', 'lifecycle_status === "queued"', 'lifecycle_status === "running"', 'lifecycle_status === "failed"', "artifactsError"]) {
  assert(artifactScreen.includes(state), `Missing artifact state: ${state}`);
}
assert(provider.includes("artifactRequestRef"));
assert(provider.includes("activeRunIdRef.current !== nextRunId"));
assert(provider.includes("setArtifacts([])"));
assert(provider.includes('setArtifactsStatus(activeRun ? "loading" : "idle")'));
assert(provider.includes("if (activeRun) await loadArtifacts(activeRun.run_id)"));

assert(storyShell.includes("readRunIdFromUrl()"));
assert(storyShell.includes('params.set("run_id", currentRunId)'));
assert(storyShell.includes('openWorkbench("artifacts")'));
assert(client.includes("/api/runs/${runId}/artifacts/${artifactId}"));
for (const forbidden of ["approval_id", "tool_proposal_id", "artifact_id"]) {
  assert(!storyShell.slice(storyShell.indexOf("function workbenchHref"), storyShell.indexOf("function changeLocale")).includes(forbidden));
}

const production = [adapter, agent, provider, storyShell, client].join("\n");
for (const forbidden of ["JSZip", "Download all", "localStorage.setItem(\"artifact", "sessionStorage.setItem(\"artifact"]) {
  assert(!production.includes(forbidden), `Forbidden artifact feature: ${forbidden}`);
}

console.log("Artifact regression guards passed.");
