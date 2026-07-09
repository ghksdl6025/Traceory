# Architecture Overview

```mermaid
flowchart TD
    User[User Question] --> Runtime[Process Intelligence Runtime]
    Runtime --> MCP[MCP Evidence Collector]
    MCP --> Tools[Process / Policy Tools]
    Runtime --> Agents[Specialist Agents]
    Agents --> Supervisor[Supervisor]
    Supervisor --> Answer[Final Answer Composer]
    Supervisor --> Web[Web Evidence Follow-up]
    Supervisor --> Proposal[Tool Proposal]
    Proposal --> Custom[Custom Function Lifecycle]
    Supervisor --> Approval[Action Approval]
    Runtime --> EventLog[Runtime Event Log]
    EventLog --> CSV[CSV Export]
    EventLog --> PM4Py[PM4Py Visualization]
```

## Module Map

- `orchestration/`: runtime, evidence collection, follow-up routing, approval, final answers, tracing, and visualization.
- `pi_agents/`: current specialist and supervisor agent definitions.
- `pi_schemas/`: current Pydantic contracts.
- `mcp_client/` and `mcp_server/`: MCP boundary for process evidence tools.
- `tools/`: local process-mining and documentation retrieval logic.
- `tool_registry/`: controlled tool metadata, proposals, validation, custom function storage, and sandboxing.
- `web_evidence/`: provider interface plus mock and OpenAI-backed providers.
- `scripts/`: current demos, golden eval, event-log export, visualization, and tool listing utilities.

## Canonical Entrypoints

- Runtime: `orchestration.process_intelligence_runtime.run_process_intelligence_runtime`
- Deterministic demo: `scripts/demo_process_intelligence_runtime.py`
- Interactive CLI: `scripts/interactive_process_intelligence_runtime.py`
- Golden eval: `scripts/run_runtime_golden_eval.py`
- Event-log export: `scripts/export_runtime_event_log.py`
- PM4Py visualization: `scripts/visualize_runtime_event_log_pm4py.py`

## Runtime Data Flow

1. User input enters the runtime.
2. `run_full_process_improvement_flow` collects MCP-backed process and policy evidence.
3. Specialist agents produce structured outputs.
4. The supervisor returns a `MultiAgentDiagnosisAnswer`.
5. The runtime either answers directly or follows a structured next step.
6. Runtime events are written for audit and process-mining analysis.

## Custom Function Branch

Tool-gap proposals are stored as metadata first. Code generation is opt-in and approval-gated. Generated code must pass AST validation and process-isolated sandbox execution before registration in the custom read-only registry. It may execute once as `event_log` evidence.

## Action Approval Branch

Action proposals require risk assessment and explicit approval. Skip leaves the request pending, reject blocks execution, and approve runs simulation only. Real email, ERP, database, RPA, customer, or vendor side effects are out of scope.

## Event Log Output Branch

Runtime traces are written under `logs/runtime_traces/`. They can be merged into `logs/runtime_event_log.csv` and visualized through PM4Py with DFG, performance, and variant outputs.
