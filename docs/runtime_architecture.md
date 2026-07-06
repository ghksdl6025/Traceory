# Runtime Architecture

## Canonical Runtime

The canonical Process Intelligence runtime entrypoint is:

```text
orchestration.process_intelligence_runtime.run_process_intelligence_runtime
```

The canonical product demo is:

```bash
python scripts/demo_process_intelligence_runtime.py --scenario process_only --export-trace-dir logs/runtime_traces
```

The older entrypoint demo remains useful for router/specialist diagnostics, but it is no longer the top-level runtime demo.

## Runtime Path

The runtime connects the verified pieces in this order:

1. `run_full_process_improvement_flow` collects MCP-backed process/documentation evidence and runs the multi-agent supervisor flow.
2. The initial `MultiAgentDiagnosisAnswer` is extracted from the flow result.
3. If the answer is ready, the runtime returns it.
4. If `next_step` requests `REQUEST_WEB_EVIDENCE` or `STORE_TOOL_PROPOSAL`, `handle_multi_agent_follow_up_route` handles the follow-up.
5. Web follow-up evidence is converted into final-answer context with `build_final_answer_evidence_context`.
6. `compose_final_answer_from_context` produces the final answer when external web evidence is available.

For tool gaps, the runtime stores the proposed read-only process-analysis tool metadata through `tool_registry`. It does not generate executable code, execute the proposed tool, or auto-register it.

## Event Log Schema

Runtime traces are exported by `orchestration.runtime_event_log`. The CSV is process-mining compatible and includes:

- `case_id`
- `trace_id`
- `event_id`
- `parent_event_id`
- `timestamp`
- `activity`
- `lifecycle_transition`
- `actor`
- `status`
- `route`
- `agent_name`
- `tool_name`
- `evidence_type`
- `approval_id`
- `proposal_id`
- `duration_ms`
- `input_summary`
- `output_summary`
- `error`
- `metadata_json`

## Visualization Path

The canonical visualization core is:

```text
orchestration.event_log_visualization
```

It is reused by:

- `scripts/visualize_process_improvement_event_log_pm4py.py`
- runtime trace export through `RuntimeEventLogger.write_all`

Runtime export writes:

- `runtime_events.jsonl`
- `runtime_events.csv`
- `activity_summary.csv`
- `runtime_process_model_frequency.png`
- `runtime_process_model_performance.png`
- `runtime_process_model_variants.png`

The Mermaid and HTML trace files are optional lightweight diagnostics:

- `runtime_trace.mmd`
- `runtime_trace.html`

## Runtime-Critical Files

- `orchestration/process_intelligence_runtime.py`
- `orchestration/process_improvement_flow.py`
- `orchestration/evidence_collector.py`
- `orchestration/followup_routes.py`
- `orchestration/final_answer_context.py`
- `orchestration/final_answer_composer.py`
- `orchestration/runtime_event_log.py`
- `orchestration/event_log_visualization.py`
- `pi_agents/multi_agent_agents.py`
- `pi_schemas/multi_agent.py`
- `mcp_client/process_mining_client.py`
- `mcp_server/process_mining_server.py`
- `tools/event_log_tools.py`
- `tools/documentation_tools.py`
- `web_evidence/provider.py`
- `web_evidence/openai_provider.py`
- `tool_registry/proposal_submission.py`
- `tool_registry/proposal_converter.py`
- `tool_registry/proposal_store.py`
- `tool_registry/proposal_validator.py`

## Deterministic MVP Components

These files are current but intentionally deterministic/MVP-level:

- `orchestration/evidence_policy.py`
- `orchestration/tool_planner.py`
- `orchestration/action_governance.py`

They should not be deleted while `run_full_process_improvement_flow` depends on them.

## Not Implemented By Design

- automatic executable tool writing
- automatic tool registration
- real business action execution
- automatic real-world side effects

Tool proposals remain metadata-only until a human reviews and implements them.
