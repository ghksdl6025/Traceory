# Post-F7 UI Remediation Plan

## 1. Status

U1 through U5 are implemented. Gate D passed local acceptance validation on
2026-07-29. Merge to `main` remains paused until the product owner explicitly
approves it.

F7 made Process Story the default experience, but browser review found that
the current interface is not yet clear enough for a first-time spreadsheet
user. This plan fixes that usability gap without changing process facts,
backend contracts, or the Advanced Workbench.

Execute one micro-phase at a time. Do not merge until U5 passes.

## 2. Product test

Every change in this plan must:

- put the process and its meaning before metrics or implementation details;
- use language understandable without process-mining knowledge;
- preserve deterministic facts and source evidence;
- remain useful without an AI key;
- reuse Journey, Process Story, evidence, and Advanced Workbench capabilities;
- avoid adding a UI framework, router, state library, or parallel analysis path.

## 3. Browser findings that block Gate D

Verified at `1440x900` and `390x844`:

1. The main process path can render as a large blank region.
2. Observed steps then appear under `Other observed paths`, which looks like a
   failed or unfinished analysis.
3. The mobile process view clips horizontally and hides essential content.
4. Home and Files are placeholder destinations that redirect users elsewhere.
5. `Advanced` and `Advanced analysis` expose implementation structure instead
   of a clear user task.
6. Limitations appear before the useful result and use technical language.
7. Alternative steps do not show where they branch from the main route.
8. The priority finding and contextual Ask are separated from the process
   evidence that gives them meaning.

These are usability blockers even when the underlying API response is valid.

## 4. Target first-use experience

Within ten seconds of loading a ready Journey, a new user should understand:

1. what work Traceory analyzed;
2. how many work items and source files are in scope;
3. the normal or representative route, or why one cannot be shown;
4. the first evidence-backed issue worth checking;
5. the next useful action.

The default information order is:

```text
Process identity and scope
-> plain-language process summary
-> main route or actionable no-route state
-> top finding and affected items
-> other routes
-> limitations and calculation details
-> contextual Ask
```

Technical details remain available through disclosure or Advanced analysis.

## 5. Micro-phases

### U1 - Make the main process state truthful

Goal: the primary process area must never look accidentally blank.

Allowed work:

- trace the ready/degraded/empty view-model states;
- render the main route only when route data exists;
- replace an absent route with a compact, actionable explanation;
- keep other observed routes visually separate from the main route;
- remove reserved empty height and accidental whole-page horizontal overflow.

Likely files:

- `src/frontend/src/features/process-story/ProcessStoryView.tsx`
- `src/frontend/src/features/process-story/adapter.ts` only if state mapping is
  incorrect;
- `src/frontend/src/styles.css`
- focused existing frontend checks or fixtures.

Do not:

- invent a route from unrelated steps;
- calculate a route in the frontend;
- change the Process Story API to hide a frontend state bug;
- redesign Home, Files, findings, or Ask.

Acceptance:

- ready data with a main route shows it;
- ready data without a main route shows no blank canvas;
- empty, degraded, and failed states remain distinct;
- frontend build passes;
- desktop browser screenshots show no unexplained empty process region.

### U2 - Put meaning and action before system detail

Goal: make the Process screen readable without product training.

Allowed work:

- show process name, scope, and a one-sentence summary first;
- move limitations below the useful result;
- rewrite visible technical labels in plain language;
- collapse formulas, sample thresholds, and provenance details by default;
- place one clear next action beside the priority finding.

Do not:

- change deterministic findings or ranking;
- hide material limitations;
- add KPI panels or a dashboard;
- add decorative cards without an information purpose.

Acceptance:

- a user can identify the process, main result, top issue, and next action
  without opening Advanced;
- `transition`, `valid timing observations`, `variant`, and similar terms are
  absent from the default story unless explained;
- limitations remain reachable and source-backed.

### U3 - Make the process readable at every supported size

Goal: essential process content must not require page-level horizontal
scrolling or manual zoom.

Allowed work:

- keep a compact connected route on wide screens;
- use a vertical route on narrow screens instead of a clipped horizontal
  strip;
- keep stage labels, direction, start, and end visible;
- make alternative routes expandable below the main route;
- preserve keyboard focus and reduced-motion behavior.

This measured mobile behavior supersedes the earlier horizontal-snap visual
default in documents 02 and 07. Update those documents during U3 so the
specification matches the accepted implementation.

Acceptance:

- screenshots pass at `1440x900`, `1024x768`, and `390x844`;
- 200% zoom remains usable;
- no essential text is below 12 px;
- English and German labels do not clip;
- no primary task depends on hover.

### U4 - Connect findings, evidence, and Ask

Goal: preserve the user's context while moving from a finding to proof or a
question.

Allowed work:

- place affected-item review next to the finding;
- reuse the existing progressive evidence panel for cases and source rows;
- place contextual Ask near the selected process or finding;
- provide suggested plain-language questions;
- preserve browser Back, Forward, and direct URL restoration.

Do not:

- add another Agent screen or runtime;
- send frontend-computed evidence;
- require AI for deterministic process use;
- expose Agent planning internals by default.

Acceptance:

- process -> finding -> affected item -> source evidence works without losing
  context;
- Ask uses the existing runtime and current IDs;
- Agent failure does not block deterministic evidence;
- Advanced DFG remains reachable.

### U5 - Finish navigation and release validation

Goal: remove dead-end navigation and decide whether Gate D can pass.

Allowed work:

- make Home useful for starting or resuming a Journey;
- make Files show actual Journey sources and mapping status;
- move Advanced analysis into one clearly labeled secondary action;
- remove placeholder-only destinations from primary navigation only if the
  same task remains reachable and the product owner approves the navigation
  adjustment.

Acceptance:

- no primary destination is a placeholder or redirect-only screen;
- keyboard navigation, focus, Escape, browser Back, and Forward work;
- loading, empty, degraded, failed, and ready states are independently clear;
- full backend tests and frontend production build pass;
- the complete browser benchmark in document 13 passes;
- Gate D is reported criterion by criterion as PASS, FAIL, or BLOCKED.

## 6. Execution rule

For every U-phase:

1. read `AGENTS.md`, `docs/product_principles.md`, this document, and the
   relevant existing master-plan specifications;
2. inspect `git status --short` and preserve unrelated changes;
3. list the smallest files expected to change;
4. implement only the named micro-phase;
5. run its focused verification;
6. capture browser evidence when UI changes;
7. commit only that phase;
8. stop and report.

If browser verification is unavailable, report it as BLOCKED. Never infer a
visual PASS from a successful build.

## 7. Merge and cleanup rule

Do not merge `feat/process-story-implementation` until U5 and Gate D pass.
Do not delete the Advanced Workbench during these phases. Generated logs,
temporary test directories, and dead code are handled only in a separately
approved cleanup after the release gate.

## 8. Next permitted work

U1 through U5 are implemented and locally verified. Gate D passed:

- benchmark Journey, finding, case, source-row, contextual Ask, Advanced DFG,
  Back, Forward, and Escape flows: PASS;
- no unresolved blocker for the default Process Story scope: PASS;
- Advanced Workbench retained as the secondary analysis view: PASS;
- the existing `experience=workbench` switch remains the rollback: PASS.

The next permitted work is an explicitly approved merge or a separately
approved cleanup phase. Neither is part of U5.
