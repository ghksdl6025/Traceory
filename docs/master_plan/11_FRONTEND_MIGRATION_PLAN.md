# Frontend Migration Plan

## 1. Current repository binding

Current files:

```text
src/frontend/src/App.tsx
src/frontend/src/workbench/WorkbenchApp.tsx
src/frontend/src/workbench/WorkbenchProvider.tsx
src/frontend/src/workbench/workbenchTypes.ts
src/frontend/src/api/
src/frontend/src/types/api.ts
src/frontend/src/adapters/processMapAdapter.ts
src/frontend/src/styles.css
```

The frontend is React/Vite, not Next.js. It has no router, query-state
library, component-test runner, or separate token framework. Do not introduce
any of those merely to match a target folder diagram.

Current `WorkbenchApp.tsx` and `WorkbenchProvider.tsx` are large. New Process
Story code must not add more story behavior to either file beyond one
integration boundary.

## 2. Target slice

Create only what the first slice needs:

```text
src/frontend/src/features/process-story/
├─ processStoryTypes.ts
├─ processStoryAdapter.ts
├─ processStoryApi.ts
├─ ProcessStoryView.tsx
└─ components/
   ├─ StoryStage.tsx
   ├─ FindingCard.tsx
   └─ EvidencePanel.tsx
```

Add files only when a component or responsibility actually exists. Do not
pre-create empty routes, hooks, stores, selectors, or test directories.

## 3. API and naming

Backend JSON remains `snake_case`. `processStoryAdapter.ts` converts it once
to frontend-friendly names if needed. Do not duplicate the same server data
in both the Workbench provider and a new provider.

The Process Story request is:

```http
GET /api/journeys/{journey_id}/process-story
```

Existing log, case, run, conversation, approval, and artifact clients remain
canonical.

## 4. Navigation compatibility

The current application uses `ScreenId` and query-string state. Initial
opt-in:

```text
?experience=story
```

No router dependency is required. Browser Back behavior continues through the
existing query-string mechanism.

Migration sequence:

1. current Workbench remains the default;
2. `experience=story` renders the new Home/Process/Files shell;
3. acceptance tests and manual review pass;
4. Process Story becomes default;
5. current Map/Statistics/Cases become contextual advanced views;
6. only then remove obsolete navigation branches.

Do not call the current Workbench "legacy" in user-facing text.

## 5. State ownership

### Server state

API response data:

- Journey;
- Process Story;
- case details;
- run status;
- conversation;
- approval and proposal state.

Fetch with the existing API client and React effects. Add a query library only
after repeated cache/race defects demonstrate a need.

### URL state

Persist only shareable navigation:

```text
experience
journey
stage
finding
case
```

### Local UI state

Keep transient state local:

- open evidence panel;
- hover and focus;
- mobile drawer;
- advanced-map zoom;
- unsaved composer text.

## 6. Rendering

The primary 4–8-stage story uses semantic HTML/CSS or the existing graph
dependencies. It must:

- fit without an unreadable global zoom;
- preserve a clear start-to-end direction;
- expose branches and loops;
- support keyboard selection;
- provide a screen-reader summary;
- open evidence progressively.

The existing React Flow/Dagre process map remains the advanced map. Do not
force it into the primary story.

## 7. Micro-phases

### F0 — Audit and fixture

- document the real app entry, ScreenId flow, API client, and provider state;
- add one static Process Story JSON fixture;
- make no visible product change.

Acceptance: frontend build passes and audit matches the repository.

### F1 — Types and adapter

- add Process Story TypeScript contract;
- add snake_case adapter;
- validate one fixture with compile-time use and a minimal runnable check.

Acceptance: no route or current screen behavior changes.

### F2 — Read-only story component

- render stages, transitions, one priority finding, and limitations;
- cover ready, degraded, loading, empty, and failed states;
- use existing styles and icons.

Acceptance: visual review at 1440×900, 1024×768, and 390×844.

### F3 — Opt-in shell

- add Home/Process/Files shell behind `experience=story`;
- mount the read-only story;
- preserve current Workbench default and query compatibility.

Acceptance: browser refresh and Back do not lose the selected Journey.

### F4 — Backend connection

- call the Journey Process Story endpoint;
- show independent story, context, and inspector loading states;
- retry failed story loading without re-uploading files.

Acceptance: no frontend calculation of process facts.

### F5 — Progressive evidence

- stage selection;
- finding selection;
- affected case list;
- existing case detail;
- source-row reference when backend support exists.

Acceptance: every displayed finding reaches machine-resolvable evidence.

### F6 — Contextual Ask

- pass `generated_log_id`, conversation ID, active finding/stage/case IDs, and
  existing filter context to `/api/runtime/query`;
- show Plan/Evidence/Answer run phases using actual events, not fake timers.

Acceptance: clearing UI selection does not erase the conversation.

### F7 — Default switch

- make Process Story the default only after release gates pass;
- move current technical views under Advanced;
- remove code only after `rg` confirms no caller and tests pass.

## 8. Performance

- do not fetch the advanced DFG until opened;
- request Process Story and summary first;
- lazy-load existing advanced view chunks where practical;
- preserve the current analysis cache;
- do not rebuild story on selection, drawer, or zoom changes.

Targets are measured on repository benchmark data:

- first story skeleton within 300 ms after response;
- interaction response within 100 ms;
- no whole-page scrolling in the desktop workbench;
- no text below 12 px for essential information.

## 9. Frontend validation

Always run:

```powershell
cd src/frontend
npm.cmd run build
```

The current package has no lint or component-test command. Do not claim those
checks ran. If component tests become necessary, add the smallest established
test setup in a dedicated phase and document the dependency decision first.
