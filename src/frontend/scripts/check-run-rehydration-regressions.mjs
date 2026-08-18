import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const source = (path) => readFileSync(new URL(`../src/${path}`, import.meta.url), "utf8");
const runUrl = source("navigation/runUrl.ts");
const provider = [
  source("workbench/WorkbenchProvider.tsx"),
  source("workbench/useWorkbenchRuntime.ts"),
].join("\n");
const agent = source("workbench/WorkbenchAgent.tsx");
const story = [
  source("features/process-story/ProcessStoryView.tsx"),
  source("features/process-story/ProcessStoryAsk.tsx"),
].join("\n");
const polling = source("hooks/useRunPolling.ts");
const runAdapter = source("adapters/runAdapter.ts");

assert(runUrl.includes("export function readRunIdFromUrl"));
assert(runUrl.includes("export function buildRunUrl"));
assert(runUrl.includes("export function replaceCurrentRunUrl"));
assert(runUrl.includes('window.history.replaceState(null, "", buildRunUrl'));
assert(!runUrl.includes("pushState"));
assert(runUrl.includes('updateParameter(url.searchParams, "run_id", context.runId)'));
assert(runUrl.includes('params.delete(name)'));
assert(runUrl.includes("url.pathname"));
assert(runUrl.includes("url.search"));
assert(runUrl.includes("url.hash"));
for (const forbidden of ["approval_id", "tool_proposal_id", "question", "answer", "user_message", "conversation"]) {
  assert(!runUrl.includes(forbidden), `Forbidden Run URL field: ${forbidden}`);
}

assert(provider.includes("readRunIdFromUrl(params.toString())"));
assert(provider.includes("getRun(nextRunId)"));
assert(provider.includes("run.log_id !== expectedLogId"));
assert(provider.includes("setPollingRunId(terminal ? null : run.run_id)"));
assert(provider.includes("runOutcome: snapshotRunOutcome(run)"));
assert(provider.includes('role: "user" as const, text: run.question, runId: run.run_id'));
assert(provider.includes("setActiveRun(run)"));
assert(provider.includes("void loadArtifacts(activeRun.run_id)"));
assert(provider.includes("activeRun?.approval_id ?? null"));
assert(provider.includes("activeRun?.tool_proposal_id ?? null"));
assert(provider.includes("loadError instanceof ApiError && loadError.status === 404"));
assert(provider.includes("replaceCurrentRunUrl({ runId: null })"));
assert(!provider.includes('experience: "workbench"'));
assert(provider.includes('screen: "agent"'));
assert(provider.indexOf("replaceCurrentRunUrl({ runId: null });", provider.indexOf("async function submitQuestion"))
  < provider.indexOf("submitRuntimeQuery(", provider.indexOf("async function submitQuestion")));
assert(provider.indexOf("const requestedRunId = readRunIdFromUrl", provider.indexOf("async function loadExistingLog"))
  > provider.indexOf("} catch (error)", provider.indexOf("async function loadExistingLog")));
assert(agent.includes("Recovered saved analysis"));
assert(agent.includes("Earlier chat messages were not restored"));

assert(story.includes("readRunIdFromUrl()"));
assert(story.includes("getRun(requestedUrlRunId)"));
assert(story.includes("run.log_id !== expectedLogId"));
assert(story.includes('role: "user" as const, text: run.question, runId: run.run_id'));
assert(story.includes("runOutcome: snapshotRunOutcome(run)"));
assert(story.includes("approvalId: run.approval_id"));
assert(story.includes("toolProposalId: run.tool_proposal_id"));
assert(story.includes("setSelectedApprovalId(run.approval_id ?? null)"));
assert(story.includes("setSelectedToolProposalId(run.tool_proposal_id ?? null)"));
assert(story.includes("setRuntimeRunId(run.run_id)"));
assert(story.includes('typeof run.options.active_finding_id === "string"'));
assert(story.includes("evidenceSummary: evidenceSummaryForFinding(runFindingId)"));
assert(story.includes("getRunEvents(runtimeRunId)"));
assert(!story.includes('experience: "story"'));
assert(story.includes("Recovered saved analysis"));
assert(story.includes("Earlier chat messages were not restored"));
assert(story.indexOf("replaceCurrentRunUrl({ runId: null });", story.indexOf("async function askAboutSelection"))
  < story.indexOf("submitRuntimeQuery(", story.indexOf("async function askAboutSelection")));
const recoverSelection = story.slice(story.indexOf("function recoverSelection()"), story.indexOf("function updateReviewTarget"));
assert(recoverSelection.includes("replaceCurrentRunUrl({ runId: null })"));
assert(recoverSelection.includes('setRuntimeError("")'));
assert(recoverSelection.includes("setConversation([])"));

assert(runAdapter.includes("export function runAssistantText"));
assert(polling.includes("err instanceof ApiError && err.status === 404"));
assert(polling.indexOf("if (err instanceof ApiError && err.status === 404) return;")
  < polling.indexOf("timer = window.setTimeout(poll, 3000)"));

const rehydrationProduction = [runUrl, provider, story, polling].join("\n");
for (const forbiddenSet of [
  'searchParams.set("approval_id"',
  'searchParams.set("tool_proposal_id"',
  'searchParams.set("question"',
  'searchParams.set("answer"',
  'searchParams.set("user_message"',
  'searchParams.set("conversation"',
  'searchParams.set("raw_user_question"',
]) {
  assert(!rehydrationProduction.includes(forbiddenSet), `Forbidden URL persistence: ${forbiddenSet}`);
}
assert(!runUrl.includes("localStorage"));
assert(!runUrl.includes("sessionStorage"));
assert(!provider.includes("localStorage"));
assert(!provider.includes("sessionStorage"));
assert(!story.includes("localStorage"));
assert(!story.includes("sessionStorage"));

console.log("Run rehydration regression guards passed.");
