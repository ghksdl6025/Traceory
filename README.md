# Process Improvement Agent

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

## Release Status

The repository is preparing for a **v0.5 Windows local preview**. It is a
single-user, localhost-first application and is not yet a production
multi-tenant service. See docs/release_plan.md for the release checklist and
the separate v1.0 gates.

## Project Purpose

This is a Process Improvement Agent / Process Intelligence backend prototype. It is a Celonis-style Agentic AI learning project for experimenting with process mining evidence, policy retrieval, governance, approval, and event-log analysis of agent runs.

The system proposes and simulates actions only. It does not perform real business execution.

## Project At A Glance

- What it is: an MCP-backed, multi-agent Process Intelligence runtime for evidence-grounded process improvement.
- Canonical commands: run the MCP server, run `scripts/demo_process_intelligence_runtime.py`, run `scripts/run_runtime_golden_eval.py`, export/visualize runtime event logs.
- Supported scenarios: `process_only`, `web_followup`, `tool_gap`, approved read-only custom function generation, and `action_approval`.
- Safety boundary: no real business execution; approvals gate simulation; custom functions are read-only, validated, sandboxed, and separated from built-in tools.
- Validation: run the full backend test suite; default non-live golden evaluation is
  available through `scripts/run_runtime_golden_eval.py`.

## Current Architecture

- The canonical runtime collects MCP-backed process evidence, runs specialist agents, supervises the answer, handles follow-up routes, checks governance, requests approval when needed, and simulates execution.
- MCP separates evidence/tool access from orchestration.
- Policy/RAG retrieval reads log-scoped Markdown, text, or text-based PDF documents, with the
  bundled sample policy retained as a default.
- Approval and execution-like behavior are audited and simulation-only.
- The unified runtime can export process-mining-compatible traces and DFG visualizations.

## Repository Structure

- `orchestration/`: current runtime, process improvement flow, tracing, approval, follow-up, and visualization.
- `pi_agents/`: current main flow agents.
- `pi_schemas/`: current Pydantic schemas.
- `mcp_client/`: thin async MCP client wrapper.
- `mcp_server/`: stable MCP tool server.
- `tools/`: local process-mining and RAG implementation logic.
- `tool_registry/`: controlled registry and safe proposal metadata for backend process-analysis tools.
- `scripts/`: current runtime demos, export, visualization, and registry utilities.
- `docs/`: canonical architecture, product direction, API, demo, evaluation,
  and production-readiness documentation.
- `tests/`: unit/offline tests for runtime, registry, safety, and visualization behavior.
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

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

Live MCP behavior is covered by the runtime demo and golden evaluation commands below.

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

In the web workbench, attach `.md`, `.txt`, or text-based `.pdf` policies,
SOPs, or SLAs in the Agent tab. PDF text is extracted and cached locally by
content hash; the agent receives only the most relevant retrieved passages.
Image-only scanned PDFs require OCR and are rejected for now. Documents are
scoped to the active uploaded log. Repeated document queries and external
web-evidence requests use local caches.

## FastAPI App Backend

Run the local API:

```bash
python -m uvicorn process_app.main:app --reload
```

OpenAPI docs are available at:

```text
http://localhost:8000/docs
```

Minimal flow:

```bash
curl -F "file=@data/sample_log2.csv" http://localhost:8000/api/logs/upload
curl http://localhost:8000/api/logs/{log_id}/profile
curl -X POST http://localhost:8000/api/runtime/query -H "Content-Type: application/json" -d "{\"log_id\":\"{log_id}\",\"question\":\"is the approval step taking too long?\"}"
curl http://localhost:8000/api/runs/{run_id}
curl http://localhost:8000/api/runs/{run_id}/artifacts
```

Event-log upload accepts CSV and XLSX files. XLSX analysis uses the first
worksheet; CSV remains the portable default.

The backend remains local-first and simulation-only: approvals can trigger simulated execution, never real business actions.

## React Frontend Workbench

```bash
cd frontend
npm install
npm run dev
```

On Windows PowerShell, use `npm.cmd run dev` if script execution policy blocks `npm`.

The primary frontend journey is Import, Overview, Agent, and Cases. Process
flow and measures live under Overview; saved logs, settings, and run files are
available as contextual utilities rather than permanent analysis tabs. Start
the backend first:

```bash
python -m uvicorn process_app.main:app --reload
```

Then upload a CSV or XLSX event log, inspect the profile/map, ask an agentic
process question, poll the run result, and open generated artifacts. Set
`VITE_API_BASE_URL` if the API is not running at `http://localhost:8000`.

## Windows Desktop Package

Build the installable Windows desktop application with:

    powershell -ExecutionPolicy Bypass -File scripts/build_windows_app.ps1

The runnable bundle is written to dist/AgenticProcessAnalyst. When Inno Setup 6
is installed, the script also creates a Setup executable under dist/installer.
The release build supports Windows Authenticode signing through
`PROCESS_APP_SIGNING_CERT_SHA1` and `-RequireSigning`, and writes a SHA-256
checksum beside the installer. Publish signed preview installers through
GitHub Releases. See docs/windows_desktop_build.md.
## Runtime Event Log Export

```bash
python scripts/export_runtime_event_log.py
python scripts/visualize_runtime_event_log.py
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
`result.json`, runtime event CSVs, and DFG visualization files. See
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

## Generated Artifacts

Generated files live under `logs/` and are ignored by git. They include JSONL traces, CSV event logs, activity summaries, and PNG visualizations.

## Documentation

- `docs/current_architecture.md`: technical architecture and safety boundaries.
- `docs/agent_first_product_direction.md`: product scope and roadmap.
- `docs/app_backend_api.md`: concise FastAPI usage reference.
- `docs/demo_guide.md`: browser and CLI demo walkthroughs.
- `docs/evaluation_guide.md`: golden evaluation commands and outputs.
- `docs/production_readiness_backlog.md`: prioritized production hardening.

## License

Released under the [MIT License](LICENSE).
