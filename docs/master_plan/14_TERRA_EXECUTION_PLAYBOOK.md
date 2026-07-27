# Terra 5.6 Execution Playbook

## 1. Operating rule

Terra runs exactly one micro-phase per session.

Every run must:

1. read the required master-plan files;
2. inspect current code and `git status`;
3. preserve unrelated and uncommitted work;
4. state the exact files it expects to change;
5. implement the smallest complete slice;
6. run required checks;
7. stop and report.

Terra must not continue automatically into the next micro-phase.

## 2. Canonical repository facts

```text
Source root:             src/
Frontend root:           src/frontend/
Backend package:         src/process_app/
Orchestration package:   src/orchestration/
Canonical session:       JourneyRecord / journey_id
Canonical event log:     generated_log_id
Agent execution:         run_id
Frontend:                React 19 + Vite 7 + TypeScript
Backend:                 FastAPI + JSON file persistence
Frontend validation:     npm.cmd run build
Backend validation:      .venv\Scripts\python.exe -m pytest
```

Never create `/api/analyses`, `analysis_id`, another runtime, another cache,
repository interfaces, or a database during this plan.

## 3. Mandatory preflight prompt

Use this at the beginning of every Terra run:

```text
You are modifying the Traceory repository.

Read:
- docs/master_plan/00_README_EXECUTION_ORDER.md
- docs/master_plan/01_PRODUCT_AND_UX_CONTRACT.md
- docs/master_plan/15_DECISION_LOG_AND_OPEN_QUESTIONS.md
- the phase-specific files listed below

Repository bindings:
- code lives under src/
- JourneyRecord/journey_id is the canonical analysis session
- generated_log_id is the canonical event log
- reuse /api/journeys, /api/logs, /api/runtime, /api/runs
- preserve current Workbench and advanced DFG
- facts and ranking are deterministic
- Agent output may explain or propose but never calculate process facts

Before editing:
1. run git status --short;
2. inspect every target file and caller;
3. report material repository drift;
4. list the smallest files to change.

Do not revert unrelated work.
Do not implement another phase.
```

## 4. Phase 0 — Repository audit only

Read:

- `00_README_EXECUTION_ORDER.md`;
- `01_PRODUCT_AND_UX_CONTRACT.md`;
- `08_PROCESS_STORY_DATA_CONTRACT.md`;
- `11_FRONTEND_MIGRATION_PLAN.md`;
- `12_BACKEND_IMPLEMENTATION_PLAN.md`.

Prompt:

```text
Task: Phase 0 repository audit only.

Inspect:
- src/frontend/src/App.tsx
- src/frontend/src/workbench/
- src/frontend/src/api/
- src/frontend/package.json
- src/process_app/main.py
- src/process_app/api/journeys.py
- src/process_app/services/journey_service.py
- src/process_app/services/analysis_cache.py
- src/process_app/schemas/api_journeys.py
- src/tools/process_mining_core.py
- src/tools/event_log_tools.py
- relevant tests

Create or update only:
- docs/master_plan/audit/CURRENT_ARCHITECTURE.md
- docs/master_plan/audit/REUSE_AND_REPLACE.md
- docs/master_plan/audit/API_GAP_REPORT.md
- docs/master_plan/audit/NEXT_PHASE_FILE_PLAN.md

Record current uncommitted files without modifying them.
Do not change production code.
Stop after the audit.
```

Stop if canonical Journey behavior differs materially from this plan.

## 5. Phase B0 — Backend contract

Read:

- `08_PROCESS_STORY_DATA_CONTRACT.md`;
- `12_BACKEND_IMPLEMENTATION_PLAN.md`;
- `13_TESTING_AND_ACCEPTANCE_CRITERIA.md`;
- Phase 0 audit.

Prompt:

```text
Task: B0 backend contract only.

Add:
- src/process_app/schemas/api_process_story.py
- one focused schema test
- one static JSON fixture only if repository tests use fixtures that way

Use journey_id and generated_log_id.
Use snake_case JSON.
Implement no service and no endpoint.
Do not modify JourneyRecord or runtime schemas.

Run focused tests, then full pytest.
Stop after B0.
```

## 6. Phase F1 — Frontend contract adapter

Read:

- `08_PROCESS_STORY_DATA_CONTRACT.md`;
- `11_FRONTEND_MIGRATION_PLAN.md`;
- `13_TESTING_AND_ACCEPTANCE_CRITERIA.md`.

Prompt:

```text
Task: F1 frontend types and adapter only.

Add the minimum files under:
src/frontend/src/features/process-story/

Implement:
- TypeScript Process Story API type matching backend snake_case;
- one adapter to the view model;
- one checked fixture use.

Do not add a route, provider, state library, test framework, or visible UI.
Run npm.cmd run build.
Stop after F1.
```

## 7. Phase B1 — Read-only story endpoint

Read:

- `08_PROCESS_STORY_DATA_CONTRACT.md`;
- `09_DISCOVERY_AND_RANKING_ALGORITHMS.md` sections 1–4;
- `12_BACKEND_IMPLEMENTATION_PLAN.md`;
- Phase 0 audit.

Prompt:

```text
Task: B1 deterministic stages/transitions and endpoint.

Implement:
- ProcessStoryService for built Journeys;
- GET /api/journeys/{journey_id}/process-story in the existing Journey router;
- ready/degraded behavior;
- existing AnalysisCache reuse with schema/algorithm version;
- focused API/service tests.

Do not implement findings or call an LLM.
Do not add /api/analyses.
Do not add repository or job abstractions.
Run focused tests, full pytest, and import check.
Stop after B1.
```

## 8. Phase F2 — Static read-only story

Read:

- `03_DESIGN_SYSTEM_TOKENS.md`;
- `04_PROCESS_STORY_SCREEN_SPEC.md`;
- `06_COMPONENT_AND_INTERACTION_SPEC.md`;
- `07_MOTION_ACCESSIBILITY_AND_RESPONSIVE.md`;
- `11_FRONTEND_MIGRATION_PLAN.md`.

Prompt:

```text
Task: F2 read-only Process Story component.

Render from a static fixture:
- process header;
- 4–8 stages and transitions;
- one finding card;
- limitations;
- loading, empty, degraded, and failed states.

Use existing CSS and dependencies.
Do not connect the backend.
Do not modify WorkbenchApp except an isolated demo mount if required.
Do not add a graph, state, router, or test dependency.
Run npm.cmd run build.
Visually inspect required viewports if browser tooling is available.
Stop after F2.
```

## 9. Phase F3 — Opt-in shell

Read:

- `01_PRODUCT_AND_UX_CONTRACT.md`;
- `02_INFORMATION_ARCHITECTURE_AND_STATE_MODEL.md`;
- `11_FRONTEND_MIGRATION_PLAN.md`.

Prompt:

```text
Task: F3 opt-in Home/Process/Files shell.

Use the existing query-string navigation.
Activate with ?experience=story.
Keep the current Workbench as the default.
Do not add React Router.
Preserve refresh and browser Back behavior.
Run npm.cmd run build and visual checks.
Stop after F3.
```

## 10. Phase F4 — Story API integration

Read:

- `08_PROCESS_STORY_DATA_CONTRACT.md`;
- `11_FRONTEND_MIGRATION_PLAN.md`;
- B1 implementation.

Prompt:

```text
Task: F4 connect Process Story endpoint.

Use the existing API client.
Fetch by journey_id.
Show independent loading/error/retry states.
Do not calculate stages, metrics, findings, or ranking in the frontend.
Do not fetch the advanced DFG until the user opens it.
Run npm.cmd run build and visual checks.
Stop after F4.
```

## 11. Phase B2 — Rework finding

Read:

- `08_PROCESS_STORY_DATA_CONTRACT.md`;
- `09_DISCOVERY_AND_RANKING_ALGORITHMS.md` sections 6–9;
- `12_BACKEND_IMPLEMENTATION_PLAN.md`.

Prompt:

```text
Task: B2 rework finding only.

Reuse detect_rework_loops_core.
Add affected case IDs, evidence references, confidence, and deterministic rank.
Preserve the existing detector public behavior.
Do not add a detector protocol unless two real implementations already require it.
Do not implement long wait or incomplete path.
Run focused tests and full pytest.
Stop after B2.
```

## 12. Phase B3 — Long-wait finding

Read:

- `09_DISCOVERY_AND_RANKING_ALGORITHMS.md` section 5;
- `12_BACKEND_IMPLEMENTATION_PLAN.md`;
- `13_TESTING_AND_ACCEPTANCE_CRITERIA.md`.

Prompt:

```text
Task: B3 long-wait finding only.

Implement:
- direct-transition waiting durations;
- documented statistical threshold;
- separate optional SLA breach;
- exclusions and limitations;
- affected cases and source references;
- deterministic rank and confidence.

Do not invent SLA values.
Do not implement incomplete path.
Run focused tests and full pytest.
Stop after B3.
```

## 13. Phase F5/B4 — Progressive evidence

This phase is split into two Terra runs.

Backend run:

```text
Expose only missing evidence resolution.
Reuse existing generated-log case endpoints.
Add source-row resolution only if the current story response is insufficient.
Run full pytest and stop.
```

Frontend run:

```text
Implement stage → finding → cases → case detail → source reference.
Use keyboard-accessible panels.
Do not duplicate case calculations.
Run frontend build and visual checks and stop.
```

## 14. Phase B5/F6 — Contextual Ask

This phase is split into two Terra runs.

Backend run:

```text
Extend the existing runtime context builder to resolve journey_id,
active_stage_id, active_finding_id, and active_case_id.
Continue using generated_log_id as log_id.
Preserve conversation, follow-up, approval, proposal, validation, and sandbox behavior.
Run full pytest and stop.
```

Frontend run:

```text
Call the existing /api/runtime/query and /api/runs APIs.
Pass only IDs and existing filter context, never frontend-computed evidence.
Show actual Plan/Evidence/Answer progress from run events.
Run frontend build and visual checks and stop.
```

## 15. Phase F7 — Default migration

Run only after release Gate C passes.

```text
Make Process Story the default.
Move Map/Statistics/Cases to Advanced/contextual access.
Keep one rollback switch.
Remove no file unless rg finds no caller and tests prove compatibility.
Run full backend tests, frontend build, and browser benchmark.
Stop and report before any cleanup deletion.
```

Cleanup deletions require a separate owner-approved run.

## 16. Stop conditions

Stop and report the smallest required owner decision when:

- the repository no longer uses Journey as canonical analysis state;
- a target file has conflicting uncommitted changes;
- required terminal states or SLA rules are unknown;
- a proposed relationship is many-to-many and not confirmed;
- source provenance cannot be preserved;
- the implementation would require `/api/analyses`, a database, or another
  runtime;
- an LLM would need to calculate or rank observed facts;
- current tests fail before the phase change;
- a requested feature conflicts with the product contract.

Do not improvise past a stop condition.

## 17. Required Terra report

```markdown
## Completed micro-phase
## Repository state observed
## Changed files
## Behavior now available
## Tests and exact commands
## Visual verification
## Deviations
## Known limitations
## Stop conditions encountered
## Next permitted micro-phase
```

Never claim a command, screenshot, lint, live service, or test was run when it
was not.
