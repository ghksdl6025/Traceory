# Process Story Screen Specification

> Implementation binding: the primary story is a simplified projection of a
> canonical Journey and its generated event log. The existing React Flow DFG
> remains available as an advanced view. The first release may use semantic
> HTML/CSS and the already installed graph utilities; no new graph dependency
> is permitted without a measured need.

## 1. Primary screen goal

Within 10 seconds of the READY state, the user must be able to identify:

1. what business process Traceory believes it analyzed;
2. what scope and perspective are active;
3. the simplified main flow;
4. the first issue to inspect;
5. how to ask a contextual question.

---

## 2. Desktop anatomy

Reference viewport: `1440 × 900`.

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ TOP BAR                                                                      │
├───────┬──────────────────────────────────────────────────────────────────────┤
│ NAV   │ Process header                                                       │
│ RAIL  │ Scope and confidence                                                 │
│       │                                                                      │
│       │ PROCESS PATH / STORY CANVAS                                           │
│       │                                                                      │
│       ├───────────────────────────────────────┬──────────────────────────────┤
│       │ Findings                              │ Ask in context               │
│       │ Priority + other findings             │ Suggested questions          │
│       └───────────────────────────────────────┴──────────────────────────────┤
└───────┴──────────────────────────────────────────────────────────────────────┘
```

### Main content measurements

At 1440px:

- viewport minus nav: `1368px`;
- horizontal padding: `32px` left/right;
- usable content width: `1304px`;
- process canvas: full usable width;
- lower grid:
  - findings: `minmax(0, 1fr)`;
  - Ask panel: `380px`;
  - gap: `24px`.

At 1024–1279px:

- Ask becomes a collapsible panel or moves below findings;
- process canvas remains first.

---

## 3. Process header

Height: content-driven, approximately `88–112px`.

Contains:

1. eyebrow: `Current process`;
2. process title;
3. one-line interpretation;
4. perspective and scope metadata;
5. confidence if below `0.85`;
6. time-range control;
7. overflow menu.

Example:

```text
Current process

Order to delivery

Traceory connected order, payment, warehouse, and delivery records
using Order ID.

Perspective: Order · 500 orders · Jan–Jun 2026
Confidence: High
```

Title:

- `heading-xl`;
- maximum two lines;
- editable through overflow menu, not inline by default.

Do not show raw file names in the primary heading.

---

## 4. Process Story canvas

### Canvas dimensions

- min height: `220px`;
- preferred height: `260px`;
- max initial height: `340px`;
- background: canvas/surface without a containing “card inside card”;
- top/bottom padding: `24px`;
- horizontal overflow allowed only inside the path viewport;
- no vertical internal scrollbar.

### Simplified stage count

Initial story shows:

- minimum: `3` stages;
- preferred: `4–8` stages;
- maximum before grouping: `9` stages.

If canonical activities exceed 9, group them into business stages. Detailed activities open inside stage details.

### Stage node

Default desktop size:

- width: `176px`;
- min height: `88px`;
- padding: `14px`;
- border: `1px solid var(--color-border)`;
- radius: `14px`;
- background: white.

Content:

1. stage icon and name;
2. contextual metric;
3. optional status label;
4. count.

Example:

```text
[warehouse icon] Warehouse handling
22 orders
Typical wait 7.2h
Long wait
```

The metric shown depends on context:

- performance view: median/typical wait;
- frequency view: count/proportion;
- finding highlight: affected count.

No raw “node frequency” label in default view.

### Stage selection

On hover:

- border becomes `--color-border-strong`;
- elevation `shadow-xs`;
- cursor pointer.

On keyboard focus:

- 2px focus ring;
- 2px offset.

On selected:

- border `2px --color-primary-600`;
- background `--color-primary-50`;
- related transitions become primary;
- unrelated nodes reduce to 60–75% visual emphasis, never disappear.

### Connections

- horizontal default;
- line thickness:
  - normal: `2px`;
  - selected: `3px`;
  - high frequency may vary only between `2–5px`;
- arrowhead at destination;
- label above line when meaningful:
  - “23 orders”;
  - “median 4h”;
  - “5 returned”.

Avoid edge labels when all values would overlap. Show detail on hover/focus.

### Branches and loops

- common branch appears on the main canvas;
- rare branches under configurable threshold collapse into `Other routes`;
- rework uses a clear loop line or a “returned to” chip;
- do not render spaghetti-like PM4Py output in the primary story.

### Zoom controls

Primary story:

- Fit;
- Zoom in;
- Zoom out;
- Reset emphasis.

Do not show graph-layout controls to non-experts.

---

## 5. Finding region

Section title:

```text
What Traceory found
```

Subcopy:

```text
Start with the first item. Each finding can be traced to real work records.
```

### Priority finding

Height: approximately `132–176px`.

Contains:

- severity icon and wording;
- finding title;
- observed fact;
- affected scope;
- one visual evidence marker;
- primary action `Review cases`;
- secondary action `Ask why`;
- confidence/limitations when relevant.

Example:

```text
Check first

22 orders waited unusually long at warehouse handling.

Their median wait was 26h, compared with 7.2h for other orders.

[Review 22 orders] [Ask why]
```

### Other findings

Display 2–5 compact rows.

Each row:

- `52–72px` high;
- icon;
- title;
- single-line evidence;
- affected count;
- chevron.

Do not initially show more than 6 findings. Additional items live under `Show all findings`.

---

## 6. Ask in context region

Width: `380px` on wide desktop.

Header:

```text
Ask about this process
```

When a stage/finding/case is selected, update to:

```text
Ask about Warehouse handling
Ask about this delay
Ask about Order #1042
```

### Suggested questions

Show 2–4 chips/buttons generated from approved templates and context.

Examples:

- Why is this step slow?
- Show the most delayed cases.
- What differs from normal cases?
- What should I check first?

### Composer

- minimum height `48px`;
- maximum expanded height `144px`;
- placeholder is contextual;
- send icon;
- shortcut hint optional;
- attachment button is not required for MVP.

The Ask area must not dominate more visual weight than the process.

---

## 7. Progressive details

### Stage drawer

Width: `420px`.

Sections:

1. stage summary;
2. typical range;
3. waiting and processing time;
4. incoming/outgoing paths;
5. related findings;
6. affected cases;
7. `Ask about this stage`.

### Finding drawer

Width: `420px` or `520px` for evidence-heavy findings.

Sections in this exact order:

1. observed fact;
2. why it was flagged;
3. affected scope;
4. comparison/baseline;
5. limitations;
6. affected cases;
7. suggested next checks;
8. evidence and source references.

### Case drawer/page

Sections:

1. business identifier;
2. outcome/status;
3. total duration;
4. timeline;
5. deviations or waits;
6. source records;
7. ask about case.

### Source row

Desktop:

- source preview in a wide drawer or full detail;
- column/value list;
- highlighted fields used by analysis;
- file name, sheet, row number;
- open/download original file only if supported safely.

---

## 8. Loading sequence

After confirmation:

```text
Finding the work sequence…
✓ Files read
✓ Related records connected
● Checking timing and repeated work
```

Then progressive reveal:

1. process title and scope;
2. stage skeletons become stages;
3. findings appear;
4. Ask suggestions appear last.

Do not animate fake progress percentages. Use real backend stages.

---

## 9. Empty/degraded examples

### No duration

> “The work sequence is available, but timing could not be compared because only one reliable timestamp was found.”

### No process

> “These rows describe current records rather than a history of steps. Traceory cannot build a process story yet.”

Actions:

- explain required data;
- choose another file;
- answer two mapping questions;
- open advanced mapping.

---

## 10. First implementation benchmark

Use a deterministic benchmark story:

```text
Order received
→ Payment
→ Warehouse handling
→ Shipment
→ Customer inquiry
```

Findings:

1. unmatched payment record;
2. long warehouse wait;
3. post-shipment inquiries.

This benchmark is for visual and integration testing only. Production must use backend results.
