# Current Architecture

## Purpose

This is a Process Intelligence backend prototype for MCP-backed process
evidence, policy/documentation retrieval, agentic supervision, safe follow-up
routes, approval handling, simulation-only actions, runtime tracing, and golden
scenario evaluation.

The system does not perform real business execution.

## Canonical Runtime

The canonical runtime entrypoint is:

```text
orchestration.process_intelligence_runtime.run_process_intelligence_runtime
```

Current user-facing scripts:

- `scripts/demo_process_intelligence_runtime.py`
- `scripts/interactive_process_intelligence_runtime.py`
- `scripts/run_runtime_golden_eval.py`
- `scripts/export_runtime_event_log.py`
- `scripts/visualize_runtime_event_log_pm4py.py`
- `scripts/list_process_analysis_tools.py`

## Runtime Path

The runtime connects:

1. `run_full_process_improvement_flow`
2. MCP-backed process/documentation evidence collection
3. multi-agent specialist and supervisor reasoning
4. follow-up routing for web evidence or tool proposals
5. final-answer context/composition
6. approval request and simulation-only action execution
7. runtime event logging and PM4Py visualization

Important runtime modules:

- `orchestration/process_intelligence_runtime.py`
- `orchestration/process_improvement_flow.py`
- `orchestration/multi_agent_graph.py`
- `orchestration/evidence_collector.py`
- `orchestration/followup_routes.py`
- `orchestration/final_answer_context.py`
- `orchestration/final_answer_composer.py`
- `orchestration/action_approval.py`
- `orchestration/action_governance.py`
- `orchestration/runtime_event_log.py`
- `orchestration/event_log_visualization.py`

## MCP Boundary

The MCP boundary is split across:

- `mcp_client/`
- `mcp_server/`
- `tools/`

Start the MCP server from the repository root with:

```bash
python -m mcp_server.process_mining_server
```

Direct file execution is not the supported startup path:

```bash
python mcp_server/process_mining_server.py
```

MCP public tool names are part of the runtime contract and should stay stable.

## Tool Registry And Custom Functions

`tool_registry/` contains controlled read-only process-analysis tool metadata,
proposal validation/storage, custom function AST validation, process-isolated
sandbox execution, custom read-only registry, and artifact storage.

Generated custom functions must remain:

- read-only
- event-log analysis only
- validated before use
- sandbox-tested before registration
- isolated from MCP/OpenAI/network/file-write/subprocess access
- separate from real business execution

## Web Evidence

`web_evidence/` contains the provider interface, mock provider, schemas, and the
OpenAI-backed provider. External web evidence is contextual support only; it is
not event-log proof.

## Event Logging And Evaluation

Runtime traces are written through `orchestration.runtime_event_log`.

Generated runtime artifacts include:

- `logs/runtime_traces/<runtime_id>/runtime_events.csv`
- `logs/runtime_event_log.csv`
- PM4Py DFG/performance/variant PNGs

Golden scenario definitions live in:

```text
evals/runtime_golden_scenarios.json
```

Run golden eval with:

```bash
.venv\Scripts\python.exe scripts/run_runtime_golden_eval.py --export-dir logs/evals
```

OpenAI web and live LLM code-generation scenarios are opt-in.
