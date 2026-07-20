# Agent-First Process Intelligence Product Direction

## Product Position

This project is not intended to reproduce the full feature set of Celonis,
SAP Signavio, UiPath Process Mining, or Fluxicon Disco.

Its product position is:

> A local-first Process Intelligence workbench where non-technical users ask
> questions in natural language and an agent uses verified process-mining
> tools to produce evidence-grounded answers and safe follow-up actions.

The project should compete on agent orchestration, evidence traceability, and
governed extensibility rather than on the number of visible analysis features.

## Product Principles

1. The user asks a business question.
2. A head orchestrator converts the question into an analysis plan.
3. Deterministic process-mining tools perform calculations.
4. The agent explains the calculated evidence in business language.
5. Detailed algorithms and provenance are available on demand.
6. Operational actions remain approval-gated and simulation-only.

```text
User question
    -> Head orchestrator
    -> Analysis plan
    -> Deterministic process-mining tools
    -> Evidence validation
    -> Plain-language answer
```

The LLM should not calculate process metrics from raw text or invent analysis
algorithms during normal operation. A generated read-only function is a
controlled fallback used only when the existing tool catalog cannot answer the
question.

## Minimum Process-Mining Feature Set

The workbench should provide the common capabilities required to inspect and
verify an agent answer, without becoming a general-purpose analytics suite.

| Capability | Supported depth |
| --- | --- |
| Event-log import | CSV preview, validation, and column mapping |
| Process map | DFG frequency and performance views with complexity control |
| Basic statistics | Cases, events, activities, duration, and time range |
| Variants | Frequency, case coverage, and representative paths |
| Cases | Filtered case groups and individual case timelines |
| Filters | Timeframe, variant, duration, activity, and attribute |
| Bottleneck analysis | Transition waiting-time evidence |
| Rework analysis | Repeated activities and repeated-path evidence |
| Export | Result, trace, CSV, and visualization artifacts |
| Evidence | Calculation, tool, filter scope, and affected-case count |

Advanced capabilities should be conditional. For example, conformance
checking should become available when a reference BPMN or Petri net is
provided, rather than occupying the default interface.

## Agent Differentiators

The agent layer should own the capabilities that distinguish this product:

- infer and maintain editable process context for each uploaded log;
- translate business questions into explicit analysis plans;
- select and call the appropriate registered analysis tools;
- recommend relevant KPIs and case filters;
- preserve separation between event-log and external-web evidence;
- explain results for non-technical users;
- retain conversation and dataset context across follow-up questions;
- detect missing analysis capabilities;
- propose evidence-based, read-only analysis functions;
- propose improvement actions through approval and audit boundaries;
- expose evidence provenance for every material claim.

The agent is an orchestrator of verified analysis, not a replacement for the
analysis engine.

## Internal Capabilities, Not User Features

Users should see an analysis purpose rather than implementation terminology.

| Internal capability | User-facing language |
| --- | --- |
| Directly-follows graph | Actual process flow |
| Transition waiting time | Delay between steps |
| Variant statistics | Most common execution paths |
| Activity repetition | Repeated work and rework |
| Conformance alignment | Deviation from the expected process |
| Case-duration percentile | Unusually slow cases |
| Custom analysis function | Additional analysis required |

Names such as `pm4py_heuristics`, `directly_follows_graph`, tool identifiers,
and raw runtime statuses should be hidden from the default UI. They may appear
in an expandable evidence or technical-details view.

## Explicit Non-Goals

Do not add these features unless the product direction changes and a validated
user need exists:

- a user-facing PQL or SQL editor;
- a general KPI formula builder;
- a drag-and-drop dashboard designer;
- a BPMN editor;
- a large built-in KPI catalog;
- menus exposing every discovery algorithm and parameter;
- a user-managed tool-registry interface;
- arbitrary Python execution;
- a broad connector marketplace;
- direct ERP, email, database, or production RPA execution.

These features would increase surface area without strengthening the
agent-first value proposition.

## Target User Experience

The canonical journey is:

```text
Import log -> Review overview -> Ask agent -> Inspect supporting cases
```

The main navigation should remain compact:

1. **Overview**: process map, core KPIs, process context, and key findings.
2. **Cases**: filtered case groups and individual timelines.
3. **Agent**: conversation, evidence, follow-up questions, and decisions.
4. **History**: previous logs, runs, approvals, and artifacts.

Actions and artifacts do not require permanent top-level workspaces. They can
appear in the relevant agent result or in History. Settings should remain a
compact utility screen.

## Answer Contract

Agent answers should follow a consistent business-facing structure:

```text
Finding
Evidence
Why it matters
Cases affected
Recommended next check
```

Rules:

- numeric claims must come from tool output;
- process evidence and web evidence must remain visibly distinct;
- calculation failure must produce a clear limitation, not a guess;
- evidence details should explain the calculation without requiring knowledge
  of the underlying library or query language;
- users should be able to open the supporting case group directly.

## Implementation Plan

### Phase 1: Freeze Product Scope

- Fix the canonical journey to Import, Overview, Agent, and Cases.
- Remove duplicate navigation and technical status labels from primary views.
- Document supported and unsupported analysis capabilities.
- Do not add general-purpose analytics UI.

### Phase 2: Complete the Minimum Mining Core

- Stabilize DFG frequency and performance calculations.
- Complete timeframe, variant, duration, activity, and attribute filters.
- Apply the same filter context to Overview, Cases, and Agent analysis.
- Define and test bottleneck and rework calculations.
- Validate behavior against multiple non-sample event logs.

### Phase 3: Consolidate Agent Orchestration

- Make the head orchestrator produce an explicit analysis plan.
- Route calculations through the registered tool catalog.
- Attach dataset, filter, and evidence context to every answer.
- Use the tool-gap route only when existing tools are insufficient.
- Preserve process context and prior findings in each conversation session.

### Phase 4: Strengthen Answer Trust

- Normalize answers to the business-facing answer contract.
- Trace numeric claims to tool output and supporting cases.
- Measure grounding, routing accuracy, and calculation accuracy.
- Fail clearly when required data is missing or invalid.

### Phase 5: Reduce the Interface

- Consolidate the essential Map and Statistics content into Overview.
- Move Actions and Artifacts into result details or History.
- Hide runtime and algorithm details by default.
- Use progressive disclosure for technical evidence.

### Phase 6: Add the Minimum Production Foundation

- Replace file-only persistence with SQLite or PostgreSQL.
- Use durable background jobs with cancellation and retry.
- Add role-based access and dataset-level authorization.
- Move generated-code execution to a container-level sandbox.
- Add production secret management and durable audit storage.

## Success Criteria

The product should be evaluated by user outcomes rather than feature count:

- A non-technical user can upload a log and ask the first question within five
  minutes.
- Every important numeric statement can be traced to a calculation and cases.
- The same question routes correctly across unrelated event logs.
- The agent identifies insufficient evidence instead of fabricating an answer.
- A recommended case group can be opened directly from the answer.
- The user does not need to understand a query language or mining algorithm.

## Decision Rule For New Features

Before adding a feature, ask:

1. Is it required to produce or verify an agent answer?
2. Is it common to the essential process-mining workflow?
3. Can the agent use it internally instead of exposing another UI control?
4. Can the existing tool catalog provide it?

If the answer to the first two questions is no, do not add it. If the answer
to the third or fourth question is yes, keep it behind the agent rather than
creating a new user-facing feature.
