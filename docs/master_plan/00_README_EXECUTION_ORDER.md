# Traceory Process Story Implementation Pack

## 1. Purpose

This pack converts Traceory from a tab-heavy technical Workbench into a
process-first experience for spreadsheet users without process-mining
expertise.

> Traceory turns spreadsheet event data into a plain-language Process Story,
> shows the evidence behind important findings, and lets the user ask grounded
> questions without requiring AI for basic analysis.

## 2. Current repository binding

```text
Source root:             src/
Frontend:                src/frontend/
Backend:                 src/process_app/
Current UI:              src/frontend/src/workbench/
Canonical session:       JourneyRecord / journey_id
Canonical event log:     generated_log_id
Agent execution:         run_id
Persistence:             JSON files
Background execution:    FastAPI BackgroundTasks + polling
Launch languages:        English and German
```

Reuse the current Journey, log analysis, runtime, evidence, approval, sandbox,
and advanced-map paths. Never create a parallel `/api/analyses` system or
`analysis_id`.

## 3. Required reading order

| Order | Document | Purpose |
|---:|---|---|
| 1 | `01_PRODUCT_AND_UX_CONTRACT.md` | Immutable product direction |
| 2 | `02_INFORMATION_ARCHITECTURE_AND_STATE_MODEL.md` | Navigation and view states |
| 3 | `03_DESIGN_SYSTEM_TOKENS.md` | Existing-style extension |
| 4 | `04_PROCESS_STORY_SCREEN_SPEC.md` | Primary story anatomy |
| 5 | `05_IMPORT_AND_CONFIRMATION_FLOW.md` | Existing Journey flow UX |
| 6 | `06_COMPONENT_AND_INTERACTION_SPEC.md` | Component behavior |
| 7 | `07_MOTION_ACCESSIBILITY_AND_RESPONSIVE.md` | Release-quality interaction |
| 8 | `08_PROCESS_STORY_DATA_CONTRACT.md` | Journey-owned story contract |
| 9 | `09_DISCOVERY_AND_RANKING_ALGORITHMS.md` | Deterministic calculations |
| 10 | `10_AGENT_CONTEXT_EVIDENCE_AND_ACTIONS.md` | Existing runtime integration |
| 11 | `11_FRONTEND_MIGRATION_PLAN.md` | Incremental frontend slices |
| 12 | `12_BACKEND_IMPLEMENTATION_PLAN.md` | Minimal backend additions |
| 13 | `13_TESTING_AND_ACCEPTANCE_CRITERIA.md` | Verification and release gates |
| 14 | `14_TERRA_EXECUTION_PLAYBOOK.md` | Copyable Terra prompts |
| 15 | `15_DECISION_LOG_AND_OPEN_QUESTIONS.md` | Fixed and blocking decisions |
| 16 | `16_POST_F7_UI_REMEDIATION_PLAN.md` | Gate D UI remediation after F7 |
| 17 | `17_PROCESS_ATLAS_AND_DATA_CATALOG_PLAN.md` | Multi-file catalog, process candidates, and focused relationship UX |

`manifest.json` records this order for tooling.

## 4. Source-of-truth precedence

1. product and safety contract;
2. fixed decisions in document 15;
3. repository facts confirmed by Phase 0 audit;
4. data and algorithm contracts;
5. backend/frontend migration plans;
6. visual defaults.

Do not silently resolve a conflict. Stop and record the smallest decision
needed.

## 5. Execution sequence

Terra executes one micro-phase per run:

```text
0   repository audit
B0  backend Process Story schemas
F1  frontend types and adapter
B1  Journey-owned read-only story endpoint
F2  static read-only story component
F3  opt-in Home / Process / Files shell
F4  story API integration
B2  deterministic rework finding
B3  deterministic long-wait finding
B4  missing progressive evidence backend
F5  progressive evidence frontend
B5  contextual runtime resolution
F6  contextual Ask frontend
F7  default migration after acceptance
U1  truthful main process state
U2  meaning and action hierarchy
U3  responsive process presentation
U4  contextual evidence and Ask
U5  navigation and Gate D validation
P1-P7 Process Atlas and data catalog
```

Backend and frontend phases are intentionally separate. A Terra run must not
combine them unless the owner explicitly approves a revised bounded phase.

Deferred: `incomplete_path`, database/repository abstraction, new router,
frontend state library, WebSocket/SSE, and a second runtime.

## 6. Definition of done

- required documents and callers inspected;
- unrelated dirty-worktree changes preserved;
- smallest complete behavior implemented;
- focused and relevant full checks pass;
- no public contract changes outside the phase;
- no process facts calculated by an LLM or frontend;
- exact commands and results reported;
- next phase not started.

## 7. Commands

Before editing:

```powershell
git status --short
rg "<target symbol>" src tests
```

Backend:

```powershell
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -c "import process_app.main"
```

Frontend:

```powershell
cd src/frontend
npm.cmd run build
```

The frontend currently has no lint or component-test command. Report that
truthfully instead of inventing a check.

## 8. Required Terra output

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

## 9. Migration rule

The current Workbench remains the default until Gate C passes. Process Story
is initially available through `?experience=story`. Existing technical screens
remain contextual or Advanced features.

Cleanup and deletion happen only in a separate owner-approved phase after
usage, tests, and `rg` prove the old path is no longer required.

After F7, Gate D remains blocked until the post-F7 UI remediation phases in
document 16 pass. Execute U1 through U5 one at a time.
