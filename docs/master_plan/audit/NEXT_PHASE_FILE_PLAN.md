# Phase 0: Next Phase File Plan

## B0 only: schema-first Process Story contract

Permitted additions:

- `src/process_app/schemas/api_process_story.py`
- `tests/process_app/test_process_story_schema.py`

Files to inspect, but not change by default:

- `src/process_app/schemas/api_journeys.py`
- `src/process_app/schemas/api_logs.py`
- `tests/process_app/test_journey_api.py`

Do not create fixtures or helper layers unless the existing test style demonstrates a real need. B0 defines types and tests serialization/defaults only; it does not add a route, compute a Story, or change frontend behavior.

## B0 acceptance checks

- schemas model the master-plan Process Story contract with explicit defaults;
- evidence references distinguish deterministic event-log evidence from contextual external evidence;
- the public response uses stable `snake_case` fields;
- no production route, service, frontend, agent, or cache behavior changes;
- focused schema tests pass.

## Later ownership boundaries

| Micro-phase | Likely owner files |
| --- | --- |
| B1 | Process Story computation service plus focused deterministic tests |
| B2 | `process_app.api.journeys` route wiring and API tests |
| B3 | Existing `AnalysisCache` integration and cache tests |
| F1-F3 | `src/frontend/src/features/process-story/` and one workbench integration boundary |
| B5 | Runtime request/context adapter only |

## Deferred decisions

- Persisted Story snapshots are not needed until cache invalidation evidence exists.
- Case-level source-row drill-down remains optional.
- New AI insight types must pass the product principles Feature Admission Test before entering the Story.
