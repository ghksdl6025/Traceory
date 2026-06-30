# Legacy Single-Agent Path

This package preserves the earlier single-agent baseline/reference implementation.

The current architecture is the process improvement agent documented in `docs/current_architecture.md`. New code should use the current process improvement entrypoint and `orchestration/process_improvement_flow.py`, not this package.

Moved legacy files:

- `legacy/single_agent/agent.py`
- `legacy/single_agent/app.py`
- `legacy/single_agent/process_graph.py`
- `legacy/single_agent/execution_logger.py`
- `legacy/single_agent/BASELINE.md`

The old root and `orchestration/` compatibility shims have been removed. Use `legacy.single_agent.*` imports for this preserved baseline code.

Schemas live under `pi_schemas/`; this legacy package imports those schema models directly.
