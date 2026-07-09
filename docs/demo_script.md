# Demo Script

## 3-Minute Demo

1. Problem: business users ask process questions, but evidence is split across event logs, policy documents, and operational context.
2. Architecture: the runtime collects MCP-backed evidence, runs specialist agents, supervises the answer, and writes a runtime event log.
3. Process-only run:

```bash
.venv\Scripts\python.exe scripts\demo_process_intelligence_runtime.py --scenario process_only --json --export-trace-dir logs\runtime_traces
```

4. Action approval simulation:

```bash
.venv\Scripts\python.exe scripts\demo_process_intelligence_runtime.py --scenario action_approval --approval-decision approve --json --export-trace-dir logs\runtime_traces
```

5. Show runtime trace output and PM4Py visualizations under `logs/runtime_traces`.
6. Safety boundary: approved actions are simulated only; `business_action_executed=false`.

## 10-Minute Demo

Start the MCP server:

```bash
.venv\Scripts\python.exe -m mcp_server.process_mining_server
```

Run the main scenarios:

```bash
.venv\Scripts\python.exe scripts\demo_process_intelligence_runtime.py --scenario process_only --json --export-trace-dir logs\runtime_traces
.venv\Scripts\python.exe scripts\demo_process_intelligence_runtime.py --scenario web_followup --use-openai-web --json --export-trace-dir logs\runtime_traces
.venv\Scripts\python.exe scripts\demo_process_intelligence_runtime.py --scenario tool_gap --json --export-trace-dir logs\runtime_traces
.venv\Scripts\python.exe scripts\demo_process_intelligence_runtime.py --scenario tool_gap --allow-custom-function-generation --custom-function-generation-decision approve --json --export-trace-dir logs\runtime_traces
.venv\Scripts\python.exe scripts\demo_process_intelligence_runtime.py --scenario action_approval --approval-decision approve --json --export-trace-dir logs\runtime_traces
```

Run golden eval:

```bash
.venv\Scripts\python.exe scripts\run_runtime_golden_eval.py --export-dir logs\evals
```

Explain that OpenAI web and live LLM custom-function scenarios are opt-in.

## Technical Deep Dive

Walk through:

- schemas: `pi_schemas/multi_agent.py`
- supervisor and specialist agents: `pi_agents/multi_agent_agents.py`
- MCP evidence collection: `orchestration/evidence_collector.py`
- runtime orchestration: `orchestration/process_intelligence_runtime.py`
- follow-up routes: `orchestration/followup_routes.py`
- custom function validation and sandbox: `tool_registry/custom_function_validator.py`, `tool_registry/custom_function_sandbox.py`
- approval simulation: `orchestration/action_approval.py`, `orchestration/action_governance.py`
- runtime event log: `orchestration/runtime_event_log.py`
- golden eval invariants: `evals/runtime_golden_scenarios.json`, `evals/runtime_invariants.py`

Interactive CLI:

```bash
.venv\Scripts\python.exe scripts\interactive_process_intelligence_runtime.py
```
