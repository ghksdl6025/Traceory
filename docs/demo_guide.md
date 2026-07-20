# Demo Guide

## Browser Workbench Demo

Use three terminals from the repository root.

1. Start the MCP server:

```bash
python -m mcp_server.process_mining_server
```

2. Start the API:

```bash
python -m uvicorn process_app.main:app --reload
```

3. Start the frontend:

```bash
cd frontend
npm run dev
```

On Windows, use `npm.cmd run dev` if PowerShell blocks `npm` scripts. If port
8000 is unavailable, start Uvicorn on another port and set
`VITE_API_BASE_URL` for the frontend.

### Walkthrough

1. Open the URL printed by Vite.
2. Import one of `data/sample_log.csv`, `data/sample_log2.csv`, or
   `data/sample_log3.csv`.
3. Review and confirm the detected case, activity, timestamp, and optional
   resource columns.
4. Inspect the process map, statistics, and case filters.
5. Ask an evidence-based process question in Agent.
6. Confirm the run reaches `completed` or displays a clear failure.
7. Inspect supporting decisions, events, and artifacts when present.
8. Reopen the log from Logs to verify saved-log reuse.

Expected behavior:

- mapping and process discovery work across logs with different column names;
- the UI shows independent loading states for map, context, and profile data;
- agent answers use the selected log and preserve evidence-source separation;
- approval never performs a real business action.

## CLI Runtime Demo

Run a reproducible process-only scenario:

```bash
python scripts/demo_process_intelligence_runtime.py --scenario process_only --json --export-trace-dir logs/runtime_traces
```

Other supported scenarios are `web_followup`, `tool_gap`, and
`action_approval`. OpenAI web evidence and live custom-function generation are
opt-in. Tool proposals are metadata-only unless generation is explicitly
approved; action approval remains simulation-only.

Interactive mode:

```bash
python scripts/interactive_process_intelligence_runtime.py
```

The CLI asks before optional web evidence, read-only custom function
generation, and simulation-only action execution. Core runtime code remains
non-interactive.

## Trace And Evaluation

Merge and visualize exported runtime traces:

```bash
python scripts/export_runtime_event_log.py
python scripts/visualize_runtime_event_log_pm4py.py
```

Run the default golden evaluation:

```bash
python scripts/run_runtime_golden_eval.py --export-dir logs/evals
```

See `docs/evaluation_guide.md` for opt-in scenarios and output files.

## Demo Limitations

- Live agent runs require a reachable MCP server and configured model access.
- Runtime jobs and records use local file-based persistence.
- There is no authentication or multi-user isolation.
- Generated-code isolation is suitable for local evaluation, not an
  untrusted production tenant boundary.
- All operational actions are simulation-only.
