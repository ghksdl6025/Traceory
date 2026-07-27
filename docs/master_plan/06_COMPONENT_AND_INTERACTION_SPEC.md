# Component and Interaction Specification

> Implementation binding: components live under
> `src/frontend/src/features/process-story/`. Keep server data in the existing
> Workbench provider/API layer during the first slice. Introduce a new state
> library only after a concrete state-ownership problem is demonstrated.

## 1. Component hierarchy

Suggested component tree:

```text
ProcessStoryPage
├─ AppShell
├─ ProcessHeader
├─ ProcessStoryCanvas
│  ├─ StoryViewport
│  ├─ StageNode[]
│  ├─ TransitionPath[]
│  ├─ BranchGroup[]
│  └─ StoryControls
├─ FindingSection
│  ├─ PriorityFinding
│  └─ FindingRow[]
├─ ContextualAsk
│  ├─ ContextLabel
│  ├─ SuggestedQuestion[]
│  ├─ AskComposer
│  └─ AnswerThread
└─ ProgressivePanel
   ├─ StageDetails
   ├─ FindingDetails
   ├─ CaseDetails
   └─ SourceRowDetails
```

Do not make `ProcessStoryPage` responsible for data transformations. Use adapters/selectors.

---

## 2. StageNode contract

```ts
interface StageNodeProps {
  stage: ProcessStage;
  selected: boolean;
  muted: boolean;
  status: "normal" | "delay" | "rework" | "incomplete" | "uncertain";
  onSelect(stageId: string): void;
  onAsk(stageId: string): void;
}
```

Required states:

- default;
- hover;
- focus-visible;
- selected;
- muted;
- loading;
- uncertain;
- error/degraded metric.

Interactions:

- click selects;
- Enter/Space selects;
- `A` when focused may open Ask only if documented in shortcut help;
- hover does not reveal essential information unavailable to keyboard users.

Accessible name example:

> “Warehouse handling, 22 orders, typical wait 7.2 hours, long-wait finding.”

---

## 3. FindingCard contract

```ts
interface FindingCardProps {
  finding: ProcessFinding;
  priority: boolean;
  selected: boolean;
  onOpen(id: string): void;
  onReviewCases(id: string): void;
  onAsk(id: string): void;
}
```

Render observed fact before interpretation.

Order:

1. severity;
2. title;
3. observed fact;
4. comparison;
5. limitations indicator;
6. actions.

Never render an LLM interpretation as the title if it changes the deterministic meaning.

---

## 4. ContextualAsk contract

```ts
interface AskContext {
  journeyId: string;
  generatedLogId: string;
  selection:
    | { kind: "process" }
    | { kind: "stage"; id: string }
    | { kind: "transition"; id: string }
    | { kind: "finding"; id: string }
    | { kind: "case"; id: string }
    | { kind: "source-row"; id: string };
  timeRange?: { from: string; to: string };
  filters?: Record<string, string[]>;
}
```

The frontend sends identifiers, not full untrusted evidence objects.

Backend resolves current evidence.

Answer display must support:

- summary;
- evidence references;
- related stage/finding highlighting;
- limitations;
- follow-up questions;
- approval request;
- tool proposal;
- error.

---

## 5. ProgressivePanel behavior

State machine:

```text
closed
→ opening
→ open(stage | finding | case | source)
→ replacing-content
→ closing
```

Rules:

- opening a case from a finding replaces panel content but preserves breadcrumb;
- Back in panel returns to finding;
- browser Back mirrors panel back;
- Escape closes the panel unless a nested modal is open;
- panel has one scroll container;
- main process remains visible on desktop;
- selected process context remains highlighted.

Header includes:

- breadcrumb;
- title;
- close;
- optional overflow.

---

## 6. Button hierarchy

### Primary

Use for the most relevant next step:

- Show the process;
- Review cases;
- Confirm;
- Approve simulation.

### Secondary

- Adjust;
- Ask why;
- Export;
- Compare.

### Tertiary/text

- Show details;
- View source;
- Learn why;
- Cancel.

Danger buttons only for destructive operations such as removing an analysis or file.

---

## 7. Tooltips and disclosure

Use tooltips for:

- unfamiliar icon;
- truncated label;
- metric definition.

Do not place paragraphs in tooltips.

Use inline disclosure for:

- confidence explanation;
- limitations;
- technical mapping;
- calculation method.

---

## 8. Tables

Tables are allowed only in:

- affected cases;
- source rows;
- advanced metrics;
- runtime trace.

Rules:

- minimum row height `44px`;
- sticky header only when table viewport exceeds available height;
- one table scroll region;
- important business identifier in first column;
- source row detail must support key-value layout on mobile;
- no table inside another scrollable card.

---

## 9. Filters

Initial Process Story filters:

- time range;
- one optional business segment;
- clear all.

Advanced filters may include:

- stage;
- path;
- outcome;
- duration range;
- file source.

Filters update the story only after the user applies them unless response is known to be under 300ms and stable.

Show the active-filter effect:

> “Showing 125 orders from the West region.”

---

## 10. Toasts and notifications

Use toast for:

- saved;
- copied;
- export started/completed;
- non-blocking retry success.

Do not use toast for:

- mapping uncertainty;
- failed analysis;
- approval decision;
- finding limitations.

Those require persistent in-context feedback.

---

## 11. Keyboard behavior

Minimum:

- Tab navigation;
- Enter/Space activation;
- Escape closes menus/panels;
- arrow keys may move between stage nodes when canvas focus is active;
- `/` focuses Ask only when not typing;
- `?` opens keyboard help if implemented.

No shortcut is required to complete the task.
