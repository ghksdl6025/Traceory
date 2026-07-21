# Current Architecture

## Purpose

This repository is a local-first Process Intelligence workbench. It combines
event-log analysis, an agentic runtime, policy and optional web evidence,
approval-gated follow-up, and auditable runtime traces.

The system does not perform real business execution. Approved actions are
simulation-only.

## System Map

```mermaid
flowchart TD
    UI[React Workbench] --> API[FastAPI App]
    API --> Runtime[Process Intelligence Runtime]
    Runtime --> MCP[MCP Evidence Collector]
    MCP --> Tools[Process and Policy Tools]
    Runtime --> Agents[Specialist Agents]
    Agents --> Supervisor[Supervisor]
    Supervisor --> Answer[Final Answer]
    Supervisor --> Web[Optional Web Evidence]
    Supervisor --> Proposal[Read-only Tool Proposal]
    Supervisor --> Approval[Action Approval]
    Runtime --> Trace[Runtime Event Log]
```

## Package Responsibilities

- `frontend/`: Vite, React, and TypeScript workbench.
- `process_app/`: FastAPI routes, app services, schemas, and file persistence.
- `orchestration/`: canonical runtime, evidence collection, routing, approval,
  final answers, tracing, and visualization.
- `pi_agents/`: specialist and supervisor agent definitions.
- `pi_schemas/`: Pydantic contracts used by the runtime and agents.
- `mcp_client/` and `mcp_server/`: stable MCP boundary.
- `tools/`: local process-mining and documentation retrieval logic.
- `tool_registry/`: controlled tool metadata, proposal lifecycle, validation,
  sandboxing, and custom read-only function storage.
- `web_evidence/`: provider interface and OpenAI-backed implementation.
- `evals/`: golden scenarios and release invariants.

Dependencies must point inward: scripts and app services may call core modules;
core modules must not import from `scripts/` or `process_app/`.

## Canonical Runtime

The canonical entrypoint is:

```text
orchestration.process_intelligence_runtime.run_process_intelligence_runtime
```

The runtime path is:

1. `run_full_process_improvement_flow` builds a controlled tool plan and collects
   MCP-backed event-log and policy evidence. The graph does not run a second,
   deterministic specialist implementation.
2. Model-backed specialist agents return structured process, policy, action, and risk
   outputs.
3. The supervisor returns a `MultiAgentDiagnosisAnswer` and next step.
4. Ready answers return immediately.
5. Structured follow-up can request external web evidence, store a tool
   proposal, or request approval.
6. Follow-up evidence is composed into the final answer when appropriate.
7. Every material runtime step is written to the runtime event log.

Important modules:

- `orchestration/process_intelligence_runtime.py`
- `orchestration/process_improvement_flow.py`
- `orchestration/evidence_collector.py`
- `orchestration/multi_agent_graph.py`
- `orchestration/followup_routes.py`
- `orchestration/final_answer_composer.py`
- `orchestration/action_approval.py`
- `orchestration/runtime_event_log.py`

## App Runtime

The FastAPI layer wraps the canonical runtime without replacing it:

```text
Upload CSV
  -> confirm column mapping
  -> profile and discover the process map
  -> ask a runtime question
  -> poll the persisted run
  -> inspect answer, decisions, events, and artifacts
```

Uploaded logs and run records use file-based persistence under `data/`.
The API resolves files by application identifiers and does not accept arbitrary
paths. OpenAPI at `/docs` is the authoritative endpoint reference; the concise
usage guide is `docs/app_backend_api.md`.

## Evidence Boundaries

Evidence types remain separate:

- `event_log`: calculated evidence from the selected uploaded log.
- `policy`: local policy or documentation evidence.
- `external_web`: optional contextual evidence; never proof of what happened
  in the event log.
- `approval`: recorded human decisions and simulation results.
- `tool_registry`: proposal, validation, or custom analysis evidence.

Numeric process claims must come from analysis tool output rather than LLM
calculation.

Uploaded `.md` and `.txt` process documents are scoped to one log under
`data/documents/` and retrieved through the existing policy MCP tool. If no
documents are attached, the bundled sample policy remains the compatibility
default. External web evidence is cached by provider, model, and normalized
request for 24 hours by default; cache metadata records hits and misses.

The model selected in Settings is used by the supervisor, specialists, final
composer, and custom-function generator. Role presets use low generation
temperatures for evidence interpretation and risk, with modestly higher values
for action proposals and final wording. Temperature influences generation but
does not make LLM output deterministic.

## Determinism And Safety

Agents make semantic decisions through structured outputs. Deterministic code
is intentionally used for schema validation, MCP wrapping, approval gates,
AST validation, sandbox restrictions, allowlists, timeouts, audit logging, and
the `business_action_executed=false` invariant.

Do not introduce keyword-based semantic routing, question-specific trigger
branches, fake runtime answers, or activity-specific calculations outside
registered analysis tools.

Generated custom functions are an approval-gated fallback. They must be
read-only, pass AST validation, run in a process-isolated sandbox, and register
only in the separate custom analysis registry. They cannot use network access,
file writes, subprocesses, OpenAI, MCP, `eval`, or `exec`.

Approval enables simulation only. The runtime does not send email, update ERP
or database state, trigger production RPA, or perform customer/vendor effects.

## Runtime Traces

Runtime export can write:

- `runtime_events.jsonl`
- `runtime_events.csv`
- `activity_summary.csv`
- PM4Py frequency, performance, and variant visualizations
- optional Mermaid and HTML diagnostics

Artifacts are generated under `logs/` and ignored by git. Merge runtime cases
with `scripts/export_runtime_event_log.py` and visualize them with
`scripts/visualize_runtime_event_log_pm4py.py`.

## Canonical Entrypoints

- API: `python -m uvicorn process_app.main:app --reload`
- MCP server: `python -m mcp_server.process_mining_server`
- Frontend: `cd frontend` then `npm run dev`
- Runtime demo: `python scripts/demo_process_intelligence_runtime.py`
- Interactive CLI: `python scripts/interactive_process_intelligence_runtime.py`
- Golden evaluation: `python scripts/run_runtime_golden_eval.py`

## Known Production Gaps

- file-based persistence rather than a database
- no authentication, RBAC, or tenant isolation
- in-process background work rather than a durable job queue
- no container-level sandbox isolation
- local secret storage and limited production observability
- no real business action execution by design

See `docs/production_readiness_backlog.md` for the prioritized hardening work.
