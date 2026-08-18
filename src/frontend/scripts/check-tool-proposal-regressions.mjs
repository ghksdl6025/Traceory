import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const source = (path) => readFileSync(new URL(`../src/${path}`, import.meta.url), "utf8");
const types = source("types/api.ts");
const adapter = source("adapters/toolProposalAdapter.ts");
const hook = source("features/tool-proposal/useToolProposalResource.ts");
const panel = source("features/tool-proposal/ToolProposalPanel.tsx");
const provider = [
  source("workbench/WorkbenchProvider.tsx"),
  source("workbench/useWorkbenchRuntime.ts"),
].join("\n");
const agent = source("workbench/WorkbenchAgent.tsx");
const processStory = [
  source("features/process-story/ProcessStoryView.tsx"),
  source("features/process-story/ProcessStoryAsk.tsx"),
].join("\n");
const storyConversation = source("features/process-story/StoryConversation.tsx");

assert(types.includes("export type ToolProposalStatus"));
assert(types.includes("status: ToolProposalStatus"));
assert(types.includes("proposal?: StoredToolProposal | null"));
assert(types.includes("validation_status?: ToolProposalValidationStatus | null"));
assert(!/proposal\?: Record<string, unknown> \| null/.test(types));
assert(!types.includes("approved_pending_implementation"));

for (const kind of ["proposed", "not_reviewable", "needs_revision", "approved", "rejected", "registered"]) {
  assert(adapter.includes(`"${kind}"`));
}
assert(adapter.includes('response.validation_status === "valid"'));
assert(adapter.includes("response.proposal?.validation_report?.is_valid !== false"));
assert(adapter.includes("Saved for future implementation"));

assert(hook.includes("export function useToolProposalResource"));
assert(hook.includes("getToolProposal"));
assert(hook.includes("decideToolProposal"));
assert(hook.includes("requestSequenceRef.current"));
assert(hook.includes("decisionInFlightRef.current"));
assert(hook.includes("proposalIdRef.current !== id"));
assert(hook.includes("decisionError instanceof ApiError && decisionError.status === 409"));
assert(hook.includes("tool_proposal_not_reviewable"));
assert(hook.includes('proposal.status === "proposed"'));
assert(!hook.includes("submitRuntimeQuery"));
assert(!/generation|sandbox|registry/i.test(hook));

assert(panel.includes("presentToolProposal"));
assert(panel.includes("Save for future implementation"));
assert(!panel.includes("Approve proposal"));
assert(panel.includes("Validation issues found"));
assert(panel.includes("Read-only analysis · Does not execute business actions"));
assert(panel.includes("No implementation has started."));
assert(!/JSON\.stringify\([^)]*(proposal|validation)/.test(panel));

assert(provider.includes("useToolProposalResource(activeRun?.tool_proposal_id ?? null)"));
assert(!provider.includes("getToolProposal"));
assert(!provider.includes("decideToolProposal"));
assert(!provider.includes("setToolProposal"));
assert(agent.includes("<ToolProposalPanel"));
assert(!agent.includes('submitToolProposalDecision("approve")'));
assert(processStory.includes("useToolProposalResource(selectedToolProposalId)"));
assert(storyConversation.includes("<ToolProposalPanel"));
assert(storyConversation.includes("toolProposalId?: string"));
assert(storyConversation.includes("toolProposalResource.reload"));
assert(!processStory.includes("getToolProposal"));
assert(!processStory.includes("decideToolProposal"));
assert(!processStory.includes("ToolProposalResponse"));
assert(!/toolProposal[^\n]*submitRuntimeQuery|submitRuntimeQuery[^\n]*toolProposal/.test(processStory));
for (const forbidden of ["approved_pending_implementation", "Approve proposal", "Generate tool", "Implement now"]) {
  assert(!`${processStory}\n${storyConversation}`.includes(forbidden), `Forbidden Process Story copy: ${forbidden}`);
}

const srcRoot = fileURLToPath(new URL("../src", import.meta.url));
const productionText = collectSource(srcRoot).join("\n");
for (const forbidden of ["approved_pending_implementation", "Approve proposal", "Implement now", "Generate tool"]) {
  assert(!productionText.includes(forbidden), `Forbidden production copy: ${forbidden}`);
}

console.log("Tool Proposal regression guards passed.");

function collectSource(directory) {
  return readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) return collectSource(path);
    return /\.(ts|tsx)$/.test(entry.name) ? [readFileSync(path, "utf8")] : [];
  });
}
