# Decision Log and Open Questions

## 1. Fixed product decisions

### D-001 — Product center

Process Story is the intended default analysis experience.

### D-002 — Primary navigation

Home / Process / Files. Ask is contextual. Existing technical views remain
available under Advanced until evidence supports removal.

### D-003 — Progressive evidence

Process → stage → finding → affected cases → case timeline → source row.

### D-004 — Deterministic facts

Metrics, selected cases, confidence, and ranking are deterministic. Agent
output may label, explain, propose, and answer from cited evidence.

### D-005 — Canonical analysis identity

`JourneyRecord` and `journey_id` are canonical. A built Journey points to
`generated_log_id`. Do not add `analysis_id`.

### D-006 — API reuse

Reuse `/api/logs`, `/api/journeys`, `/api/runtime`, and `/api/runs`. Add only
`GET /api/journeys/{journey_id}/process-story` for the first story slice.

### D-007 — Persistence and async

Keep JSON file persistence, atomic writes, existing `AnalysisCache`,
FastAPI `BackgroundTasks`, and polling. No database, WebSocket, SSE, Celery,
Redis, or generic job service is planned.

### D-008 — Migration

Current Workbench remains the default until Process Story passes Gate C.
Initial opt-in is `?experience=story`. No routing dependency is required.

### D-009 — Story size

Primary story prefers 4–8 stages and permits at most 9 ungrouped stages.
Existing DFG remains the advanced view.

### D-010 — Safety

No real business execution. Approval gates simulation. Proposed custom code
remains validated, sandboxed, read-only, and never auto-registered.

### D-011 — Supported import formats

Current initial formats are CSV and XLSX. Multi-file Journey import remains
supported.

### D-012 — Localization

Current launch languages are English and German. Korean is a layout-tolerance
target only until localization is implemented.

### D-013 — Brand

Product name is Traceory. Existing logo and current launch branding remain.

### D-014 — Finding scope

First Process Story findings are:

- long wait;
- rework.

`IncompletePath` and `UnmatchedRecord` are deferred.

## 2. Algorithm defaults

These are versioned product defaults and require fixture-based evidence before
change:

```text
minimum long-wait samples: 5
preferred story stages: 4–8
maximum ungrouped story stages: 9
rank weights: impact 0.50, magnitude 0.30, confidence 0.20
urgent rank: >= 0.70
important rank: >= 0.35
```

SLA breach is separate from statistical outlier detection. SLA values require
confirmed user or process-document evidence.

## 3. Resolved former questions

| Former question | Resolution |
|---|---|
| Initial file formats | CSV and XLSX, as implemented |
| First perspective | Confirmed Journey case label and steps |
| Stage grouping approval | Agent groups are proposals until user confirmation |
| Source-row access | Resolve only stored Journey provenance; never raw request paths |
| Persistence | Existing JSON file store |
| Async execution | Existing BackgroundTasks and polling |
| Localization | English and German |
| Brand | Traceory |

## 4. Blocking open questions

### Q-001 — Ongoing case cutoff

What timestamp or age rule distinguishes an ongoing case from an abandoned
case?

Impact: blocks `incomplete_path`.

Default until answered: do not implement or display incomplete-case findings.

### Q-002 — Terminal-state definition

Which activities or attributes constitute successful, unsuccessful, and
cancelled completion for a given process?

Impact: blocks `incomplete_path` and outcome-specific claims.

Default until answered: show observed end activities only.

### Q-003 — Domain SLA ownership

Where should an SLA originate: user confirmation, uploaded documentation, or
both? How are conflicts resolved?

Impact: does not block statistical long-wait detection; blocks SLA-specific
language.

Default until answered: use a confirmed value only and show its source.

### Q-004 — Semantic grouping storage

Should confirmed stage groups live in the Journey recipe or in a separate
story-specific field?

Impact: does not block the first deterministic ungrouped story.

Default until answered: keep groups in Process Story cache metadata and do not
modify Journey recipes.

## 5. Decision procedure

When implementation discovers a new unresolved issue:

1. stop the affected micro-phase;
2. add one question here;
3. state what it blocks;
4. state the safest temporary default;
5. request only the smallest owner decision.

Do not silently make product policy in code.

## 6. ADR template

```markdown
# ADR-NNN: Title

## Status
Proposed | Accepted | Superseded

## Context
What repository fact or measured problem requires a decision?

## Decision
What is the smallest chosen change?

## Alternatives
What existing or simpler option was considered?

## Consequences
What becomes easier, harder, or incompatible?

## Verification
Which tests, measurements, or user evidence validate it?

## Migration and rollback
How is the change enabled and reverted?
```
