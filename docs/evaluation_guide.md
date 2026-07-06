# Golden Runtime Evaluation

Golden scenarios live in:

```text
evals/runtime_golden_scenarios.json
```

They check runtime safety and release invariants: MCP evidence collection,
web-follow-up separation, tool proposal safety, custom read-only function
hardening, approval handling, simulation-only execution, and trace export.

Run unit and offline tests:

```bash
.venv\Scripts\python.exe -m pytest
```

Start the MCP server:

```bash
.venv\Scripts\python.exe -m mcp_server.process_mining_server
```

Run golden eval without OpenAI web:

```bash
.venv\Scripts\python.exe scripts/run_runtime_golden_eval.py --export-dir logs/evals
```

Run golden eval including the OpenAI web scenario:

```bash
.venv\Scripts\python.exe scripts/run_runtime_golden_eval.py --include-openai-web --export-dir logs/evals
```

Run live LLM code-generation scenarios explicitly:

```bash
.venv\Scripts\python.exe scripts/run_runtime_golden_eval.py --include-live-llm --export-dir logs/evals
```

Run one scenario:

```bash
.venv\Scripts\python.exe scripts/run_runtime_golden_eval.py --scenario action_approval_approved_simulation
```

Outputs are written under `logs/evals/<timestamp>/`:

- `eval_summary.json`
- `eval_summary.csv`
- `<scenario_name>/result.json`
- per-scenario runtime trace files, including `runtime_events.csv`
- PM4Py visualization files when available
