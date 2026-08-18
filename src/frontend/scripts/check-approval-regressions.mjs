import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const source = (path) => readFileSync(new URL(`../src/${path}`, import.meta.url), "utf8");
const types = source("types/api.ts");
const adapter = source("adapters/approvalAdapter.ts");
const hook = source("features/approval/useApprovalResource.ts");
const panel = source("features/approval/ApprovalPanel.tsx");
const provider = [
  source("workbench/WorkbenchProvider.tsx"),
  source("workbench/useWorkbenchRuntime.ts"),
].join("\n");
const agent = source("workbench/WorkbenchAgent.tsx");
const app = source("workbench/WorkbenchApp.tsx");

assert(types.includes("status: ApprovalStatus"));
assert(types.includes("approval?: ApprovalRecord | null"));
assert(types.includes("action_execution_result?: ActionExecutionResult | null"));
assert(!/action_execution_result\?: Record<string, unknown>/.test(types));
assert(!/approval\?: Record<string, unknown>/.test(types));

for (const kind of ["pending", "approved", "approved_missing_execution", "simulation_failed", "rejected"]) {
  assert(adapter.includes(`"${kind}"`));
}
assert(adapter.includes("!execution.simulation_only || execution.real_execution_performed || execution.business_action_executed || approval.production_executed"));

assert(hook.includes("export function useApprovalResource"));
assert(hook.includes("getApproval"));
assert(hook.includes("decideApproval"));
assert(hook.includes('approval?.status === "pending"'));
assert(hook.includes('approval?.status === "approved"'));
assert(hook.includes("decisionInFlightRef.current"));
assert(hook.includes("requestSequenceRef.current"));
assert(hook.includes("approvalIdRef.current !== id"));
assert(hook.includes("decisionError instanceof ApiError && decisionError.status === 409"));

assert(panel.includes("presentApproval"));
assert(panel.includes("presentation.decisionOpen"));
assert(panel.includes("presentation.recoveryAvailable"));
assert(panel.includes("presentation.executionVisible && execution"));
assert(panel.includes("action_execution_result"));
assert(panel.includes("Simulation only · No production system was changed."));
assert(panel.includes("Complete simulation"));
assert(!/JSON\.stringify\([^)]*(approval|action_execution)/.test(panel));

assert(provider.includes("useApprovalResource(activeRun?.approval_id ?? null)"));
assert(!provider.includes("getApproval"));
assert(!provider.includes("decideApproval"));
assert(agent.includes("<ApprovalPanel"));
assert(!agent.includes("submitApprovalDecision(\"approve\")"));

assert(app.includes("presentApproval(approval, approvalStatus)"));
assert(!app.includes('activeRun?.approval_id && <span className="pill warning">'));

console.log("Approval regression guards passed.");
