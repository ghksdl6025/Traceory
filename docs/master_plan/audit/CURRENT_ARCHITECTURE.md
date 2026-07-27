# Phase 0: Current Architecture

## Audit scope

- Branch: `feat/process-story-implementation`
- Scope: repository audit only
- Production code changed: none

## Canonical analysis lifecycle

```text
Upload source logs
  -> create Journey
  -> confirm relationships and event steps
  -> build Journey
  -> generated event log (`generated_log_id`)
  -> profile / process map / cases / variants
  -> optional runtime question and conversation
```

`JourneyRecord` is the canonical multi-file analysis state. `JourneyService.build_event_log()` produces the generated log and records the source-row provenance needed to trace a derived event back to an uploaded file.

## Existing reusable building blocks

| Area | Current owner | Audit result |
| --- | --- | --- |
| Journey persistence and build | `process_app.services.journey_service` | Canonical; reuse |
| Journey API | `process_app.api.journeys` | Canonical; extend only for Process Story |
| Generated-log provenance | `JourneyService.build_event_log()` | Present; reuse |
| DFG, variants, waits | `tools.process_mining_core` | Deterministic and tested; reuse |
| Profiles, cases, filters | `process_app` log/case services | Existing backend source of truth; reuse |
| Runtime and conversation | `orchestration` plus runtime/conversation APIs | Keep separate from deterministic Story computation |
| File cache | `process_app.services.analysis_cache.AnalysisCache` | Reuse with explicit Story cache identity |

## Frontend architecture

The Vite/React entrypoint is `src/frontend/src/App.tsx`, which mounts `WorkbenchProvider` and `WorkbenchApp`. The existing provider owns log, profile, map, case, variant, and runtime state. The workbench already contains a Journey Builder and opens the generated log after a Journey build.

The provider and app are large integration surfaces. A Process Story feature should be isolated under `src/frontend/src/features/process-story/` and connected through one deliberate boundary; it should not expand the provider into a second application shell.

## Existing verification coverage

- `tests/process_app/test_journey_api.py`: multi-file Journey build and provenance.
- `tests/test_multi_file_demo.py`: multi-file demo fixtures.
- `tests/test_process_mining_core.py`: deterministic process-mining results, including PM4Py reference comparisons.
- `tests/process_app/test_cases_variants_api.py`: backend-owned filtering and variants.
- `tests/test_architecture_boundaries.py`: protected dependency directions.

## Material drift decision

No material drift was found between the master plan and the current canonical Journey architecture. The plan can proceed from B0 without an architecture-reconciliation phase.
