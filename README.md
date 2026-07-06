# Process Improvement Agent

## Project Purpose

This is a Process Improvement Agent / Process Intelligence backend prototype. It is a Celonis-style Agentic AI learning project for experimenting with process mining evidence, policy retrieval, governance, approval, and event-log analysis of agent runs.

The system proposes and simulates actions only. It does not perform real business execution.

## Current Architecture

- Entrypoint router decides whether a question goes to a specialist, the main process improvement flow, or clarification.
- Specialist-only routing handles narrow policy, risk, action, or process questions.
- The main process improvement flow collects evidence, runs specialist agents, supervises the answer, checks governance, requests approval when needed, and simulates execution.
- MCP separates evidence/tool access from orchestration.
- Policy/RAG retrieval reads local process documentation.
- Approval and execution-like behavior are audited and simulation-only.
- The unified runtime can export process-mining-compatible runtime traces and PM4Py visualizations.

## Repository Structure

- `orchestration/`: current process improvement flow, routing, tracing, approval, and event-log conversion.
- `pi_agents/`: current entry router, specialist, and main flow agents.
- `pi_schemas/`: current Pydantic schemas.
- `mcp_client/`: thin async MCP client wrapper.
- `mcp_server/`: stable MCP tool server.
- `tools/`: local process-mining and RAG implementation logic.
- `tool_registry/`: controlled registry and safe proposal metadata for backend process-analysis tools.
- `scripts/`: current runtime demos, export, visualization, and registry utilities.
- `legacy/single_agent/`: preserved single-agent baseline/reference path.
- `examples/`: legacy and manual example scripts.
- `docs/`: architecture, runtime scenarios, and backend extension notes.
- `tests/`: unit/offline tests plus opt-in MCP integration tests.
- `data/`: sample event log and process policy data.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

On macOS/Linux, activate with:

```bash
source .venv/bin/activate
```

## Running Tests

Default unit/offline tests:

```bash
python -m pytest
```

MCP integration tests:

```bash
RUN_MCP_INTEGRATION=1 python -m pytest
```

On Windows PowerShell:

```powershell
$env:RUN_MCP_INTEGRATION="1"; python -m pytest
```

## Running The MCP Server

Supported:

```bash
python -m mcp_server.process_mining_server
```

Unsupported:

```bash
python mcp_server/process_mining_server.py
```

Direct file execution does not put the repository root on Python's import path.

## Running The Canonical Runtime Demo

Deterministic, flag-driven mode:

```bash
python scripts/demo_process_intelligence_runtime.py --scenario process_only --json --export-trace-dir logs/runtime_traces
```

Interactive mode:

```bash
python -m mcp_server.process_mining_server
python scripts/interactive_process_intelligence_runtime.py
```

In interactive mode, type the question in the terminal. The CLI asks before using OpenAI web evidence, before generating read-only custom analysis code, and before simulation-only action execution. Core runtime code remains non-interactive.

Older router/specialist and partial-flow diagnostics live under
`examples/legacy/diagnostics/`.

## Runtime Event Log Export

```bash
python scripts/export_runtime_event_log.py
python scripts/visualize_runtime_event_log_pm4py.py
```

This merges `logs/runtime_traces/*/runtime_events.csv` into `logs/runtime_event_log.csv`.

## Golden Runtime Evaluation

Start the MCP server, then run the release-stabilization scenarios:

```bash
.venv\Scripts\python.exe -m mcp_server.process_mining_server
.venv\Scripts\python.exe scripts/run_runtime_golden_eval.py --export-dir logs/evals
```

OpenAI web evidence scenarios are opt-in:

```bash
.venv\Scripts\python.exe scripts/run_runtime_golden_eval.py --include-openai-web --export-dir logs/evals
```

Live LLM custom-function generation scenarios are also opt-in with
`--include-live-llm`.

Outputs include `eval_summary.json`, `eval_summary.csv`, per-scenario
`result.json`, runtime event CSVs, and PM4Py visualization files. See
`docs/evaluation_guide.md`.

## Controlled Process-Analysis Tools

The controlled tool registry is implemented in `tool_registry/`. It currently registers read-only process-analysis tools backed by `tools/event_log_tools.py`:

- `find_transitions_by_keyword`
- `get_average_waiting_times`
- `get_case_durations`
- `get_transition_waiting_times`

List registered tools with:

```bash
python scripts/list_process_analysis_tools.py
python scripts/list_process_analysis_tools.py --json
```

## Tool Proposal Demo

The safe proposal flow validates, stores, reviews, and exports a disabled `ToolSpec` draft. It does not execute proposed code, create a handler, or register the proposed tool automatically.

```bash
python scripts/demo_tool_proposal_flow.py
python scripts/demo_tool_proposal_flow.py --json
```

## Generated Artifacts

Generated files live under `logs/` and are ignored by git. They include JSONL traces, CSV event logs, activity summaries, and PNG visualizations.

## Runtime Docs

- `docs/runtime_architecture.md`
- `docs/runtime_scenarios.md`
- `docs/evaluation_guide.md`

## Legacy Baseline

The legacy single-agent baseline lives under `legacy/single_agent/`. It is preserved for reference and regression only. New code should use the current process improvement architecture.
