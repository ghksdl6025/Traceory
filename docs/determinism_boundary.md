# Determinism Boundary

Semantic routing should come from agent structured outputs. Deterministic code is allowed for safety, contracts, protocol wrapping, audit logs, and bounded execution.

## Allowed Determinism

- Pydantic/schema validation
- enum and status normalization
- structured-contract correction in the runtime
- MCP protocol wrapping
- approval gates
- proposal validation
- AST validation for generated read-only functions
- sandbox restrictions
- registry allowlists
- timeout/output limits
- process-isolated generated-code execution
- runtime event logging and CSV export
- no business-action execution checks
- simulation-only action execution gates

These checks are intentionally deterministic and fail closed. They do not decide
what the user means; they only decide whether generated code is safe enough to
store, test, register in the custom read-only registry, or execute once as
`event_log` evidence.

## MVP Deterministic Components Kept

- `orchestration/evidence_policy.py`: keyword-based evidence requirements. Kept because `run_full_process_improvement_flow` still uses it to avoid missing mandatory process/documentation evidence.
- `orchestration/tool_planner.py`: keyword-based tool planning. Kept because the current MCP-backed flow depends on it.
- `orchestration/evidence_collector.py`: deterministic MCP tool calls from policy/plan. Kept as protocol/control code.
- `web_evidence/openai_provider.py`: fixed prompt and provider parsing. Kept as provider adapter behavior, not user-question routing.

## Not Allowed For New Runtime Behavior

- new keyword-based route decisions
- question-specific if/else follow-up triggers
- hardcoded tool-gap triggers
- fake demo answers presented as natural runtime output
- hardcoded business-action approvals outside explicit approval gates
- hardcoded activity-specific analysis outside registered tools

If a future feature needs to infer intent, it should be represented as agent
structured output first, then enforced by deterministic contract/safety code.

## Phase 6C Custom Function Boundary

Read-only custom analysis functions may be generated only after explicit approval. They are validated with AST checks, sandbox-tested on in-memory event logs in a child process, registered only in the separate custom read-only registry, and may be executed once as `event_log` evidence in a child process.

They must not:

- execute business actions
- modify source event logs
- call OpenAI or MCP
- use network, file writes, subprocesses, `eval`, `exec`, or `compile`
- register into the built-in static process-analysis registry

High-risk RPA/action tools remain out of scope.

## Phase 6D Action Boundary

Action/RPA proposals are not the same as read-only process-analysis functions.
They may imply external effects such as email, ERP/database updates, customer or
vendor notification, RPA bots, or operational state changes. The runtime may
create approval requests and record approve/reject/skip decisions, but approved
actions are executed only through the simulation helper. Runtime results and
events must keep `business_action_executed=false`.

Deterministic approval gates are allowed here because they enforce declared
structured output and safety constraints. They must not infer user intent with
new keyword routing.

The platform sandbox may use `multiprocessing` to terminate a child process on
timeout. That is containment logic, not generated-tool behavior. On Windows,
portable memory quotas are not fully enforced here; production hardening should
move generated execution into a container or worker with network disabled,
isolated filesystem namespace, and OS-level limits such as seccomp/AppArmor or
the platform equivalent.
