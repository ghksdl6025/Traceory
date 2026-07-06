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

If the answer declares `request_human_approval`, the runtime creates or reuses an approval request, records an explicit demo/user decision, and only runs simulation-only execution when the decision is `approve`. `skip` leaves approval pending. `reject` records rejection and runs no simulation. No real business action is executed.

For tool gaps, the runtime stores the proposed read-only process-analysis tool metadata through `tool_registry`. By default it does not generate executable code, execute the proposed tool, or auto-register it.

If custom function generation is explicitly allowed and approved, the runtime may generate one read-only analysis function, validate it with AST checks, sandbox-test it on in-memory event logs in a child process, register it in the separate custom read-only registry, and execute it once as `event_log` evidence in a child process. Timeout terminates the child process. This path does not register into the built-in static registry and does not perform business actions.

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

Approval/action events use the same CSV fields. Approval nodes populate `approval_id`, `route`, `status`, `actor`, and `output_summary`; simulation nodes record that execution was simulation-only and `business_action_executed=false` in metadata.

## Visualization Path

The canonical visualization core is:

```text
orchestration.event_log_visualization
```

It is reused by:

- runtime trace export through `RuntimeEventLogger.write_all`

Runtime export writes:

- `runtime_events.jsonl`
- `runtime_events.csv`
- `activity_summary.csv`
- `runtime_process_model_frequency.png`
- `runtime_process_model_performance.png`
- `runtime_process_model_variants.png`

All runtime cases can be merged for analysis with:

```bash
python scripts/export_runtime_event_log.py
```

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
- `tool_registry/custom_function_schemas.py`
- `tool_registry/custom_function_validator.py`
- `tool_registry/custom_function_sandbox.py`
- `tool_registry/custom_analysis_registry.py`
- `tool_registry/custom_function_store.py`

## Deterministic MVP Components

These files are current but intentionally deterministic/MVP-level:

- `orchestration/evidence_policy.py`
- `orchestration/tool_planner.py`
- `orchestration/action_governance.py`

They should not be deleted while `run_full_process_improvement_flow` depends on them.

## Not Implemented By Design

- real business action execution
- automatic real-world side effects

High-risk action/RPA tools remain out of scope. Action/RPA proposals can enter the approval loop, but approved actions are simulated only. Low-risk read-only analysis functions are different: after explicit generation approval, they may pass validation/sandbox checks, register into the custom read-only registry, and execute once as `event_log` evidence.

Generated custom functions are not allowed to use network, file IO,
subprocesses, OpenAI, MCP, `eval`, `exec`, or unsafe imports. Windows memory
quotas are not fully enforced by the local process sandbox; production should
use a containerized or dedicated worker with OS-level resource and network
controls.
