# Runtime Scenarios

## Canonical Demo

Use this deterministic script for reproducible end-to-end runtime checks:

```bash
python scripts/demo_process_intelligence_runtime.py --scenario process_only --json --export-trace-dir logs/runtime_traces
```

Supported scenarios:

- `process_only`: natural MCP-backed process evidence and supervisor answer.
- `web_followup`: natural web-evidence follow-up for external/current/industry/common-cause questions; use `--use-openai-web --force-web-followup` only as a fallback demo.
- `action_approval`: natural action proposal, approval request, and simulation-only execution when approved.
- `tool_gap`: natural tool proposal follow-up when the process analyst declares a missing read-only process-analysis capability.

Tool-gap follow-up is proposal-only by default: it stores metadata for human/developer review, does not generate executable code, does not execute the proposed tool, and does not auto-register it.

Approved read-only custom function lifecycle:

```bash
python scripts/demo_process_intelligence_runtime.py --scenario tool_gap --allow-custom-function-generation --custom-function-generation-decision approve --json --export-trace-dir logs/runtime_traces
```

This approved path generates one read-only analysis function, validates it, sandbox-tests it, registers it only in the custom read-only registry, and executes it once as `event_log` evidence. It does not execute business actions.

Action approval scenarios:

```bash
python scripts/demo_process_intelligence_runtime.py --scenario action_approval --approval-decision skip --json --export-trace-dir logs/runtime_traces
python scripts/demo_process_intelligence_runtime.py --scenario action_approval --approval-decision reject --json --export-trace-dir logs/runtime_traces
python scripts/demo_process_intelligence_runtime.py --scenario action_approval --approval-decision approve --json --export-trace-dir logs/runtime_traces
```

`skip` leaves approval pending. `reject` records rejection and does not simulate execution. `approve` runs simulation-only execution. All paths keep `business_action_executed=false`; real RPA, email, ERP, database, or customer/vendor side effects remain out of scope.

## Interactive CLI

Start the MCP server:

```bash
.venv\Scripts\python.exe -m mcp_server.process_mining_server
```

Run the interactive runtime:

```bash
.venv\Scripts\python.exe scripts/interactive_process_intelligence_runtime.py
```

Example:

```text
Question: Based on the shipment delay evidence, recommend a safe remediation action and ask me before applying it.
Use OpenAI web evidence when needed? [y/N]: n
Allow read-only custom function generation if needed? [y/N]: y

Approval required:
This will only run a simulation. No real email, ERP update, database write, or RPA action will be executed.
Approve simulation-only action? [approve/reject/skip]: approve
```

Interactive mode uses runtime decision callbacks. The core runtime does not call `input()` directly.

## Diagnostic Scripts

The current diagnostic script kept under `scripts/` is:

- `scripts/demo_tool_proposal_flow.py`: safe proposal validation/store/review/export diagnostic.

Older partial-flow diagnostics were archived under:

```text
examples/legacy/diagnostics/
```

Diagnostics should not own reusable business logic. Core code should live under
`orchestration`, `tool_registry`, `web_evidence`, `pi_agents`, `pi_schemas`, or
`tools`.

## Visualization Scripts

These are thin wrappers around `orchestration.event_log_visualization`:

```bash
python scripts/export_runtime_event_log.py
python scripts/visualize_runtime_event_log_pm4py.py
```

`export_runtime_event_log.py` merges `logs/runtime_traces/*/runtime_events.csv` into `logs/runtime_event_log.csv`.
`visualize_runtime_event_log_pm4py.py` writes DFG and variant images under `logs/runtime_event_log_visualizations/`.
Runtime trace visualization is generated automatically when the runtime demo is run with `--export-trace-dir`.

## Golden Evaluation

Golden scenario definitions live in:

```text
evals/runtime_golden_scenarios.json
```

Run the release-stabilization eval without OpenAI web:

```bash
.venv\Scripts\python.exe scripts/run_runtime_golden_eval.py --export-dir logs/evals
```

Run OpenAI web scenarios explicitly:

```bash
.venv\Scripts\python.exe scripts/run_runtime_golden_eval.py --include-openai-web --export-dir logs/evals
```

Live LLM custom-function generation scenarios are opt-in with
`--include-live-llm`.

See `docs/evaluation_guide.md` for output files and one-scenario runs.

Legacy entrypoint event-log scripts live under:

```text
examples/legacy/entrypoint_event_log/
```

## Future Work

- possible removal of Mermaid/HTML runtime trace files after PM4Py views are sufficient
- possible archival of low-level demos after equivalent runtime scenarios exist
