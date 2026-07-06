# Current Architecture

## Current Purpose

This project is a Process Improvement Agent / Process Intelligence prototype. It is a Celonis-style learning project for exploring agentic AI, process mining evidence, policy/documentation retrieval, governance, approval, and process mining of the agent execution itself. See `README.md` for the root project guide and `docs/backend_extension_plan.md` for planned backend extension points.

The system proposes and simulates actions only. It does not perform real business execution. It is backend-oriented, but it is not exposed as an HTTP API yet.

## Canonical Runtime Path

The canonical Process Intelligence runtime is:

```text
orchestration.process_intelligence_runtime.run_process_intelligence_runtime
```

The main product demo is:

```text
scripts/demo_process_intelligence_runtime.py
```

It connects MCP-backed evidence collection, multi-agent supervisor reasoning, optional follow-up routing, final-answer composition, runtime event logging, CSV export, and PM4Py/process visualization.

The router/specialist diagnostic demo is still available:

```text
examples/legacy/diagnostics/run_entrypoint_demo.py
```

The entrypoint asks `pi_agents.entry_router_agent` to choose a route. The route is either:

- specialist-only mode
- main process improvement mode
- needs clarification

## Specialist Routing Path

Specialist routing is for narrow single-perspective requests only. The available specialist agents are:

- policy specialist
- risk specialist
- action specialist
- process specialist

This path is not the main diagnosis flow. It directly dispatches to one specialist when the user asks for only that perspective.

## Main Process Improvement Path

The main process improvement path runs the full current architecture:

- deterministic evidence collection
- `orchestration.multi_agent_graph`
- MCP process mining evidence
- policy/documentation retrieval
- supervisor agent with agents-as-tools integration
- action proposal
- risk/governance assessment
- human approval when needed
- simulated action execution

The reusable flow is:

```text
orchestration/process_improvement_flow.py
```

Its main function is:

```text
run_full_process_improvement_flow
```

## MCP Boundary

The MCP boundary is split across:

- `mcp_client/`
- `mcp_server/`
- `tools/`

The MCP server exposes process mining tools, documentation/RAG tools, approval tools, and simulated execution tools. Tool names are part of the current runtime contract and should not be changed casually.

Start the MCP server from the repository root with:

```bash
python -m mcp_server.process_mining_server
```

Direct file execution is not the supported startup path:

```bash
python mcp_server/process_mining_server.py
```

That form does not put the repository root on Python's import path, so imports such as `tools.*` may fail.

## Event Logging And Process Mining Of The Agent

Agent execution is logged by:

- `orchestration.trace_logger`
- `orchestration.runtime_event_log`
- `orchestration.trace_to_event_log` for legacy/mixed trace conversion compatibility

Important generated artifacts include:

- `logs/runtime_traces/<runtime_id>/runtime_events.csv`
- `logs/runtime_event_log.csv`

The current runtime event log is exported with:

```bash
python scripts/export_runtime_event_log.py
```

Legacy entrypoint event-log scripts are archived under `examples/legacy/entrypoint_event_log/`.

## Golden Runtime Evaluation

Release-stabilization scenarios are defined in:

```text
evals/runtime_golden_scenarios.json
```

Run them with:

```bash
.venv\Scripts\python.exe scripts/run_runtime_golden_eval.py --export-dir logs/evals
```

OpenAI web evidence scenarios are skipped unless `--include-openai-web` is set.

## Current User-Facing Scripts

Current scripts are:

- `scripts/demo_process_intelligence_runtime.py`
- `scripts/interactive_process_intelligence_runtime.py`
- `scripts/export_runtime_event_log.py`
- `scripts/visualize_runtime_event_log_pm4py.py`
- `scripts/run_runtime_golden_eval.py`
- `scripts/list_process_analysis_tools.py`
- `scripts/demo_tool_proposal_flow.py`

Future backend extensions such as internet search, user-defined agents, and a frontend API layer are planned in `docs/backend_extension_plan.md`; they are not implemented yet. A safe metadata-only process-analysis tool proposal flow exists, but it does not generate, execute, or auto-register tool code.

## Legacy Single-Agent Path

The earlier single-agent path is preserved only as a legacy baseline and regression reference. It now lives under:

- `legacy/single_agent/agent.py`
- `legacy/single_agent/app.py`
- `legacy/single_agent/process_graph.py`
- `legacy/single_agent/execution_logger.py`
- `legacy/single_agent/BASELINE.md`
- Stage 7 regression tests

The old root and `orchestration/` compatibility shims for this code have been removed. New code should use the current process improvement architecture, not the legacy single-agent path.

Schemas live under `pi_schemas/`. New and maintained code should import from `pi_schemas.*`, not old root-level schema modules.

## Handoff Comparison And Examples

The legacy handoff comparison demo is:

```text
examples/legacy/run_stage10_handoff_demo.py
```

It was used to compare SDK handoff behavior. The current entrypoint directly dispatches to specialist agents after routing instead of relying on triage handoff for the main route.

## Generated Artifacts

Generated artifacts live under:

```text
logs/
```

They include JSONL trace logs, CSV event logs, and PNG visualizations. These files are ignored by git.

## Controlled Process-Analysis Tool Registry

The controlled registry describes and dispatches explicitly registered backend process-analysis tools. It is separate from the MCP server runtime; the registered process-analysis handlers reuse the same local implementation functions in `tools/event_log_tools.py`.

The registry is implemented in:

```text
tool_registry/
├── schemas.py
├── registry.py
├── process_analysis_registry.py
├── proposal_validator.py
├── proposal_store.py
├── proposal_exporter.py
├── proposal_converter.py
└── proposal_submission.py
```

Current registered read-only tools are:

- `find_transitions_by_keyword`
- `get_average_waiting_times`
- `get_case_durations`
- `get_transition_waiting_times`

They require event-log evidence, do not require approval, and are marked read-only. The registry is for controlled backend tool discovery/dispatch, not business action execution.

List the registry contents with:

```bash
python scripts/list_process_analysis_tools.py
python scripts/list_process_analysis_tools.py --json
```

## Tool Proposal Flow

The tool proposal flow is metadata-only. It validates a proposed process-analysis tool spec, stores the proposal, records a human review decision, and exports a disabled `ToolSpec` draft for developer review.

It intentionally does not:

- execute proposed code
- create a Python handler
- register the proposed tool automatically
- perform business actions

The demo script is:

```bash
python scripts/demo_tool_proposal_flow.py
python scripts/demo_tool_proposal_flow.py --json
```

The default demo store is `logs/tool_proposal_demo.json`, which is a generated artifact and ignored by git.
