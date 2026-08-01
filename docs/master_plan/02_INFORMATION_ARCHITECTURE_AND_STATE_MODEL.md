# Information Architecture and State Model

> Implementation binding: product lifecycle labels in this document are view
> states derived from existing `JourneyRecord.status`, log readiness, and run
> lifecycle. They are not a fourth persisted state machine. During migration,
> navigation remains compatible with the current `ScreenId` and query-string
> mechanism; a routing dependency is not required.

## 1. Application structure

```text
Application
├─ Home
│  ├─ Recent analyses
│  ├─ Start new analysis
│  └─ Resume pending confirmation
├─ Process
│  ├─ Process Story
│  ├─ Finding details
│  ├─ Affected cases
│  ├─ Case timeline
│  ├─ Source rows
│  ├─ Ask in context
│  └─ More
│     ├─ Advanced process map
│     ├─ Detailed statistics
│     ├─ Runtime trace
│     └─ Export
└─ Files
   ├─ Uploaded files
   ├─ File profiles
   ├─ Relationship summary
   ├─ Mapping provenance
   └─ Replace / remove / add file
```

Utility navigation:

- workspace selector;
- analysis title;
- time filter;
- export;
- settings;
- help;
- user menu.

---

## 2. Analysis lifecycle states

Canonical lifecycle:

```text
EMPTY
→ UPLOADING
→ PROFILING
→ INFERRING
→ NEEDS_CONFIRMATION | NEEDS_MAPPING_HELP | STORY_BUILDING
→ READY
→ DEGRADED
→ FAILED
```

### EMPTY

No files are attached.

Primary action: `Add work files`

### UPLOADING

One or more files are being transferred.

Show per-file progress. Allow cancel.

### PROFILING

Backend reads:

- sheet names;
- columns;
- types;
- sample values;
- missingness;
- uniqueness;
- timestamp candidates;
- identifier candidates.

### INFERRING

Backend proposes:

- analysis perspective;
- file relationships;
- case identifier;
- activity representation;
- timestamps;
- process feasibility;
- confidence.

### NEEDS_CONFIRMATION

Inference is usable but requires a semantic confirmation.

Example:

> “This appears to describe an order-to-delivery process using Order ID.”

Actions:

- `Yes, continue`
- `Adjust`

### NEEDS_MAPPING_HELP

Confidence or structural validity is below the safe threshold.

Show only the minimum questions required.

### STORY_BUILDING

The canonical event representation and findings are being built.

### READY

The Process Story is available.

### DEGRADED

A partial story exists, but one or more capabilities are unavailable.

Examples:

- no reliable duration because timestamps are incomplete;
- cases are visible, but cross-file payment matching is uncertain;
- process path is available, but findings are limited.

### FAILED

No valid story can be produced.

Never replace this state with a plausible mock process in production.

---

## 3. Process screen selection state

At most one primary selection is active.

```ts
type ProcessSelection =
  | { kind: "process" }
  | { kind: "stage"; stageId: string }
  | { kind: "transition"; transitionId: string }
  | { kind: "finding"; findingId: string }
  | { kind: "case"; caseId: string }
  | { kind: "source-row"; sourceRefId: string };
```

Secondary state may include:

- active time filter;
- active segment/filter;
- open details layer;
- agent conversation;
- comparison mode.

Selecting a deeper object must preserve its ancestors.

Example:

```text
source row
→ belongs to case
→ belongs to finding
→ concerns stage
→ belongs to process
```

---

## 4. URL state

Initial deep-link shape using the current query-string navigation:

```text
?experience=story&journey=:journeyId
?experience=story&journey=:journeyId&stage=:stageId
?experience=story&journey=:journeyId&finding=:findingId
?experience=story&journey=:journeyId&case=:caseId
?experience=story&journey=:journeyId&source=:sourceRefId
```

Optional:

```text
&from=2026-01-01
&to=2026-06-30
&segment=region:west
&ask=:conversationId
```

Rules:

- only one of `stage`, `finding`, `case`, `source` is canonical in the URL;
- deeper selections imply parent context fetched from the backend;
- browser Back closes the current progressive layer before leaving Process;
- refresh restores the selected context;
- invalid IDs show a recoverable not-found state.

---

## 5. Desktop screen regions

```text
┌────────────────────────────────────────────────────────────────────────────┐
│ Top bar: analysis title / scope / time filter / utilities                 │ 64
├──────┬─────────────────────────────────────────────────────────────────────┤
│ Nav  │ Main process story                                                 │
│ rail │                                                                     │
│ 72   │                                                                     │
│      │                                                     Context drawer  │
└──────┴─────────────────────────────────────────────────────────────────────┘
```

- Top bar height: `64px`
- Navigation rail width: `72px`
- Expanded navigation width: `232px`
- Main minimum width before compact mode: `960px`
- Context drawer width: `420px`
- Wide evidence drawer width: `520px`
- Ask panel width: `400px`
- Main content horizontal padding:
  - 1280+ viewport: `32px`
  - 1024–1279: `24px`
  - below 1024: `16px`

Only one right-side panel may be open at a time.

---

## 6. Mobile/tablet transformation

### 768–1023 px

- navigation becomes compact top/side control;
- process path becomes a connected vertical route;
- finding panel moves below process path;
- context drawer becomes `min(520px, 46vw)`.

### Below 768 px

- top bar height: `56px`;
- bottom navigation: Home / Process / Files;
- process path remains a connected vertical route with start, direction, and
  end visible without horizontal scrolling;
- selected stage details open as a full-height bottom sheet;
- findings appear in a vertical list;
- Ask opens as a full-screen sheet;
- source rows use a dedicated page, not a narrow table.

---

## 7. Empty, loading, and error states

Every region must define:

- skeleton state;
- empty state;
- partial state;
- error state;
- retry action.

Do not use a full-screen spinner after a story has already loaded. Preserve visible content and update the affected region.

---

## 8. Migration switch

The new experience must begin behind:

```text
experience=story
```

Suggested behavior:

```text
absent  → existing Workbench
present → new Process Story
```

The URL may support an explicit preview:

```text
?experience=story
```

Do not delete the old Workbench until migration acceptance criteria pass.
