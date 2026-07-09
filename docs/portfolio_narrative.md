# Agentic Process Intelligence Runtime for Evidence-Grounded Process Improvement

## Summary

This project is a multi-agent Process Intelligence backend prototype. It collects process evidence through MCP-backed tools, combines process, policy, and optional web evidence, detects missing analysis capabilities, can generate read-only custom process-analysis functions after approval, validates and executes them in isolated child processes, supports approval-gated simulation of remediation actions, and logs the full runtime as a process event log for audit and visualization.

## Problem

Business users ask ambiguous process questions such as whether an approval or shipment step is taking too long. The evidence needed to answer those questions is usually fragmented across event logs, policy documents, external context, and operational systems. Agentic systems also need clear safety boundaries before proposing or executing actions. For Process Intelligence use cases, every agent decision should be traceable enough to audit and analyze like a process.

## Architecture

The canonical entrypoint is `orchestration.process_intelligence_runtime.run_process_intelligence_runtime`.

Runtime flow:

1. A user asks a process improvement question.
2. The Process Intelligence runtime collects MCP-backed process evidence.
3. Local process tools and policy/RAG retrieval provide event-log and documentation evidence.
4. Specialist agents analyze process, policy, action, and risk signals.
5. The supervisor produces a structured answer and next step.
6. Follow-up routes may request external web evidence or store a tool proposal.
7. The final answer composer merges follow-up evidence when needed.
8. Runtime events are exported to CSV and visualized with PM4Py.

## Runtime Scenarios

- `process_only`: MCP-backed process evidence and supervisor answer.
- `web_followup`: optional OpenAI web evidence for external/current context.
- `tool_gap`: stores a proposal when the agent identifies a missing read-only analysis tool.
- `tool_gap` with approved custom function: generates, validates, sandbox-tests, registers, and executes one read-only custom analysis function.
- `action_approval`: creates an approval request and supports skip/reject/approve paths.
- interactive CLI: prompts the user before web evidence, custom code generation, and simulation-only action execution.

## Custom Analysis Lifecycle

1. A tool gap is detected by structured agent output.
2. The proposed tool metadata is stored for review.
3. User approval is required before code generation.
4. A read-only implementation is generated.
5. AST validation rejects unsafe imports, file writes, subprocesses, network access, `eval`, and `exec`.
6. The function is tested in a process-isolated sandbox.
7. Passing functions are registered only in the custom read-only registry.
8. The function may run once on the current event log.
9. The result is returned as `event_log` evidence.
10. No production or business action is executed.

## Action Approval Lifecycle

The runtime may produce an action proposal and risk assessment. If approval is required, it creates an approval request and records a skip, reject, or approve decision. Approval only enables simulation-only execution. The system does not send email, update ERP/database state, trigger real RPA, or perform customer/vendor side effects.

## Safety And Determinism Boundary

Agents make semantic decisions through structured outputs. Deterministic code enforces schemas, validation, sandboxing, approval gates, audit logs, and fail-closed runtime contracts. The current runtime avoids keyword-based semantic routing, hardcoded source-domain preference lists, and real business action execution.

## Evaluation

Validation includes default pytest coverage, golden runtime scenarios, optional OpenAI web evidence scenarios, and optional live LLM custom-function scenarios. Safety invariants include:

- `business_action_executed=false`
- web evidence is not treated as `event_log` proof
- sandbox failure prevents registration
- approval is required before simulation

Current validation after cleanup: `123 passed, 1 skipped`; default non-live golden eval passes.

## Limitations

- not production-ready
- no tenant isolation
- no persistent registry database
- no RBAC
- no containerized worker yet
- Windows multiprocessing does not enforce strong memory quotas
- real RPA/external side effects are out of scope
- current event log and policy data are demo-scale

## Future Production Backlog

- containerized execution worker
- tenant/workspace isolation
- RBAC and approval roles
- persistent registry and versioning
- evaluation dashboard
- cost and latency tracking
- PII redaction
- deployment and observability
