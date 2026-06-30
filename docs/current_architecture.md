# Current Architecture

## Current Purpose

This project is a Process Improvement Agent / Process Intelligence prototype. It is a Celonis-style learning project for exploring agentic AI, process mining evidence, policy/documentation retrieval, governance, approval, and process mining of the agent execution itself.

The system proposes and simulates actions only. It does not perform real business execution.

## Current Runtime Path

The main user-facing demo is:

```text
scripts/run_entrypoint_demo.py
```

That script calls:

```text
orchestration.process_improvement_entrypoint.run_process_improvement_entrypoint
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

## Event Logging And Process Mining Of The Agent

Agent execution is logged by:

- `orchestration.trace_logger`
- `orchestration.trace_to_event_log`

Important generated artifacts include:

- `logs/process_improvement_entrypoint_runs.jsonl`
- `logs/process_improvement_event_log.csv`

The event log can be exported, visualized, and analyzed with PM4Py-oriented scripts.

## Current User-Facing Scripts

Current scripts are:

- `scripts/run_entrypoint_demo.py`
- `export_process_improvement_event_log.py`
- `visualize_process_improvement_event_log_pm4py.py`
- `analyze_process_improvement_event_log_pm4py.py`

## Legacy Single-Agent Path

The earlier single-agent path is preserved for baseline and regression reference:

- `agent.py`
- `app.py`
- `orchestration/process_graph.py`
- `orchestration/execution_logger.py`
- `BASELINE.md`
- Stage 7 regression tests

This path is legacy, but it remains useful for comparison and should not be deleted without an explicit cleanup decision.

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
