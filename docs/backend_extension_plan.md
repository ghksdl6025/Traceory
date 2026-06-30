# Backend Extension Plan

## Goal

The goal is a backend-ready Process Improvement Agent whose stable capabilities can later be called by a frontend. This document describes future extension points; it does not describe implemented features.

## Feature 1: Agent-Authored Process Analysis Functions

A future agent may propose a new process analysis function when existing tools are insufficient. A safe design should require:

- The agent proposes the function, purpose, inputs, outputs, and sample cases.
- A human reviews and approves the function before execution.
- The approved function is registered through a controlled tool registry.
- Tests or sample input/output checks are required before activation.
- No arbitrary generated code executes without approval.
- Future code should live in a controlled plugin/tool registry, not ad-hoc across unrelated files.

## Feature 2: Internet/Web Search Tool

Web search should be exposed as a tool behind a stable interface. Search results should include provenance and citations, and they should be treated as evidence rather than unquestioned truth.

The system should distinguish:

- Process evidence from event logs and process tools.
- Policy evidence from local documentation/RAG.
- External web evidence from internet search.

Internet search should be optional/configured, not hardwired into every run.

## Feature 3: User-Defined Agents

Future user-defined agents should use a validated agent specification format with:

- Name
- Role
- Instructions
- Allowed tools
- Output schema
- Guardrails

Available agents should be managed through a registry. New agents should be validated before activation. Production-like backend behavior should not rely on uncontrolled prompt-only agents.

## Backend API Readiness

Likely future backend service boundaries:

- Run a process improvement question.
- List available agents.
- List available tools.
- Submit an approval decision.
- Export or analyze an event log.
- Retrieve a run trace.
- Register a proposed tool or agent after validation.

## Safety/Governance

- Execution-like actions require human approval.
- Real business execution is not implemented yet.
- Audit logs should be kept for decisions and simulated execution.
- Generated code must be reviewed before use.
- External evidence must include citations/provenance.

## Not Implemented Yet

The following are future work:

- Dynamic code-writing process analysis tools.
- Internet search tool.
- User-defined agent registry.
- Frontend API layer.
