# Runtime Scenarios

## Canonical Demo

Use this script for end-to-end runtime checks:

```bash
python scripts/demo_process_intelligence_runtime.py --scenario process_only --json --export-trace-dir logs/runtime_traces
```

Supported scenarios:

- `process_only`: natural MCP-backed process evidence and supervisor answer.
- `web_followup`: natural web-evidence follow-up for external/current/industry/common-cause questions; use `--use-openai-web --force-web-followup` only as a fallback demo.
- `action_approval`: constructed marker only; approval-loop integration is future work.
- `tool_gap`: natural tool proposal follow-up when the process analyst declares a missing read-only process-analysis capability.

Tool-gap follow-up is proposal-only by default: it stores metadata for human/developer review, does not generate executable code, does not execute the proposed tool, and does not auto-register it.

Approved read-only custom function lifecycle:

```bash
python scripts/demo_process_intelligence_runtime.py --scenario tool_gap --allow-custom-function-generation --custom-function-generation-decision approve --json --export-trace-dir logs/runtime_traces
```

This approved path generates one read-only analysis function, validates it, sandbox-tests it, registers it only in the custom read-only registry, and executes it once as `event_log` evidence. It does not execute business actions.

## Diagnostic Scripts

These scripts are intentionally narrower than the canonical runtime demo:

- `scripts/demo_mcp_evidence_collection.py`: low-level MCP evidence collection diagnostic.
- `scripts/demo_real_multi_agent_mcp_flow.py`: main flow diagnostic before follow-up runtime orchestration.
- `scripts/demo_openai_web_evidence.py`: provider-level OpenAI web evidence diagnostic.
- `scripts/demo_followup_route_openai_web_evidence.py`: follow-up route diagnostic with a constructed answer.
- `scripts/demo_final_answer_with_openai_web_evidence.py`: final-answer composer diagnostic with constructed web-evidence need.
- `scripts/demo_agent_generated_tool_proposal.py`: agent-generated proposal storage diagnostic.
- `scripts/demo_tool_proposal_flow.py`: safe proposal validation/store/review/export diagnostic.
- `scripts/run_entrypoint_demo.py`: router and specialist-dispatch diagnostic.

None of these scripts should own reusable business logic. Core code should live under `orchestration`, `tool_registry`, `web_evidence`, `pi_agents`, `pi_schemas`, or `tools`.

## Visualization Scripts

These are thin wrappers around `orchestration.event_log_visualization`:

```bash
python scripts/export_process_improvement_event_log.py
python scripts/analyze_process_improvement_event_log_pm4py.py
python scripts/visualize_process_improvement_event_log_pm4py.py
```

Runtime trace visualization is generated automatically when the runtime demo is run with `--export-trace-dir`.

## Future Work

- approval-loop integration in the unified runtime
- possible removal of Mermaid/HTML runtime trace files after PM4Py views are sufficient
- possible archival of low-level demos after equivalent runtime scenarios exist
