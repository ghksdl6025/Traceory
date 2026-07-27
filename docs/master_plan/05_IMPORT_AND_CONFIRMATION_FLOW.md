# Import and Confirmation Flow

> Implementation binding: reuse the current Journey endpoints for multi-file
> upload, relationship suggestions, step suggestions, confirmation, recipe,
> undo, and build. Extend those contracts only where Process Story lacks data.
> Do not rebuild this flow under a new analysis API.

## 1. Goal

The import flow must make multiple business files feel safe and understandable without exposing a join-builder as the default experience.

The flow has four user-visible steps:

```text
Add files
→ Read and connect
→ Confirm interpretation
→ View Process Story
```

Advanced mapping is conditional.

---

## 2. Add-files screen

### Desktop layout

Centered content width: `680px`.

Header:

> “Add the files that describe this work”

Supporting copy:

> “Orders, payments, deliveries, tickets, or other related files can be added together.”

Drop zone:

- width: full container;
- min height: `220px`;
- dashed 1.5px border;
- radius `18px`;
- icon `32px`;
- primary label;
- supported formats;
- browse button.

Supported initial formats must be derived from backend capability. Do not claim XLSX support if only CSV is implemented.

### File list

Each file row shows:

- file name;
- size;
- type;
- upload progress/status;
- remove action;
- validation error.

Maximum file count and size must come from server capability response.

---

## 3. Profiling/progress screen

Show real steps:

```text
Reading files
Finding identifiers shared across files
Checking dates and status changes
Building a possible work sequence
```

Each status maps to a backend job event.

Status values:

```ts
type ImportStepStatus = "pending" | "running" | "complete" | "warning" | "failed";
```

Do not expose:

- pandas;
- dataframe;
- schema inference;
- join key;
- event-log conversion.

A details disclosure may show technical diagnostics for advanced users.

---

## 4. Interpretation confirmation

### High-confidence confirmation

Use when:

- structural validity passes;
- perspective confidence ≥ `0.85`;
- identifier confidence ≥ `0.85`;
- time ordering is feasible;
- unresolved relationship conflicts are zero or explicitly non-blocking.

Example:

> “This appears to be an order-to-delivery process.”

> “Traceory used Order ID to connect four files and ordered the records by their timestamps.”

Actions:

- `Yes, show the process`
- `Adjust`

Secondary disclosure:

- files included;
- proposed perspective;
- identifier;
- date fields;
- confidence;
- known limitations.

### Medium-confidence confirmation

Use when confidence is `0.60–0.84`.

Example:

> “This may be an order-to-delivery process, but two interpretations are possible.”

Show up to three choices with plain-language explanations.

### Low-confidence help

Use when confidence < `0.60` or structural validity fails.

Ask one question at a time.

Allowed question types:

1. What does one row represent?
2. Which value identifies the same item across files?
3. Which column tells us what happened?
4. Which column tells us when it happened?
5. Are these files snapshots or histories?

Do not display the full mapping form unless the user opens Advanced.

---

## 5. Progressive mapping UI

Advanced mapping has three conceptual blocks:

### A. Perspective

> “What are we following through the process?”

Examples:

- order;
- support ticket;
- invoice;
- employee request.

### B. Identity

> “Which field refers to the same item over time?”

Show candidate columns with:

- example values;
- uniqueness;
- cross-file match rate;
- confidence;
- reason.

### C. Step and time

Depending on data shape:

- event table: activity column + timestamp;
- status-history table: status + changed-at;
- wide lifecycle table: milestone columns converted into events;
- snapshot table: explicitly unsupported or limited.

The UI must describe the shape before asking technical fields.

---

## 6. File relationship display

Default summary:

```text
Orders
  connected by Order ID
Payments
  connected by Order ID
Warehouse
  connected by Order ID
Shipments
```

Show confidence and unmatched records.

Advanced graph rules:

- file as node;
- relationship as edge;
- edge label is business key;
- unmatched rate;
- cardinality:
  - one-to-one;
  - one-to-many;
  - many-to-one;
  - many-to-many warning.

Many-to-many relationships require explicit handling and must not be silently flattened.

---

## 7. Correction and provenance

Every inferred choice stores:

```text
value
source: inferred | user_confirmed | user_corrected | imported_config
confidence
reason
timestamp
```

User corrections override inference for the current analysis.

Do not retrain or globally memorize a correction without a separate feature.

---

## 8. Error handling

Examples:

### Unsupported file

> “This file type is not supported in the current version.”

### Empty file

> “No readable rows were found.”

### No shared identifiers

> “The files may be related, but Traceory did not find a reliable common identifier.”

### Conflicting timestamps

> “Some records occur before their supposed starting event. Review the date fields.”

### Snapshot-only data

> “This file appears to contain only the latest state of each item, not a history of work steps.”

Every error must explain:

- what was observed;
- what is needed;
- the smallest next action.

---

## 9. Acceptance criteria

- User can upload one supported file.
- User can upload multiple supported files.
- Progress reflects backend states.
- High-confidence analysis can proceed in one confirmation.
- Low-confidence analysis does not fabricate a story.
- Advanced mapping can correct perspective, identifier, activity, and time.
- Provenance of every mapping choice is stored.
- User can return from Process to Files without losing the analysis.
