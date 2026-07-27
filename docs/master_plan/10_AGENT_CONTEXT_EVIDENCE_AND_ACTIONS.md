# Agent Context, Evidence, and Actions

> Implementation binding: contextual Ask continues through
> `POST /api/runtime/query` and the existing runtime, conversation, evidence,
> approval, proposal, validator, and sandbox paths. `journey_id` identifies the
> Process Story; `generated_log_id` is passed as `log_id`. Do not create a
> second Agent runtime for Process Story.

## 1. Role of the agent

The agent helps the user understand the currently visible process context.

The agent must not replace deterministic process analysis.

Correct division:

```text
Backend analytics:
  what happened, how often, how long, which cases, which rows

Agent:
  explain, compare, propose hypotheses, ask clarifying questions,
  summarize evidence, suggest next investigation
```

---

## 2. Context payload

Frontend sends:

```json
{
  "journey_id": "journey_123",
  "generated_log_id": "log_456",
  "selection": {
    "kind": "finding",
    "id": "finding_long_wait_warehouse"
  },
  "time_range": {
    "from": "2026-01-01",
    "to": "2026-06-30"
  },
  "filters": {},
  "question": "Why is warehouse handling slow?"
}
```

Backend resolves authoritative context.

Do not trust the frontend to provide final metrics or evidence text.

---

## 3. Context resolution

For a selected finding, backend gathers:

- finding contract;
- target stage/transition;
- metric and baseline;
- affected-case sample;
- comparison-case sample;
- relevant attributes;
- source references;
- data limitations;
- internal policy evidence if available;
- external web evidence only when explicitly needed.

Sampling must be deterministic and auditable.

---

## 4. Answer structure

Default answer:

1. direct response;
2. observed evidence;
3. possible explanations;
4. limitations;
5. next check.

Example:

```text
Warehouse handling is slow mainly in 22 orders that waited far beyond
the usual range.

Evidence
- affected median wait: 26h
- other orders: 7.2h
- 15 of the 22 cases came from the same route

Possible explanation
The concentration suggests a route-specific issue, but the event history
does not show whether staffing, stock availability, or a system delay caused it.

Next check
Compare the delayed cases by route and product category.
```

Do not bury limitations at the end in faint text.

---

## 5. Evidence display

Each factual claim may reference:

- aggregate metric;
- affected cases;
- source rows;
- internal policy;
- external web source.

Clicking evidence highlights or opens the relevant UI object.

Evidence labels:

```text
Process data
Case evidence
Source row
Internal policy
External context
```

Never label external context as proof of an internal process event.

---

## 6. Agent status mapping

Existing runtime statuses should be adapted into contextual UI:

| Runtime status | UI |
|---|---|
| `answered_without_followup` | answer |
| `answered_after_followup` | answer with additional evidence |
| `needs_tool_proposal` | capability proposal card |
| `approval_pending` | approval card |
| `approval_rejected` | persistent rejected state |
| `answered_after_approval` | answer + simulation result |
| `blocked_by_risk` | safety explanation and alternative |

Do not navigate away from Process.

---

## 7. Tool proposal UX

Card content:

- requested analysis;
- why current tools cannot answer;
- proposed read-only capability;
- data it will use;
- safety constraints;
- expected output;
- approve / decline.

Default remains proposal-only.

Custom function constraints remain:

- read-only;
- no network;
- no file writes;
- no subprocess;
- isolated process;
- validation before registration;
- no business action.

---

## 8. Action proposal UX

Initial action categories:

- inspect affected cases;
- compare a segment;
- create an export;
- save investigation;
- simulate a remediation;
- request approval.

Approval card must show:

- proposed action;
- target;
- expected effect;
- evidence;
- reversibility;
- simulation-only status;
- approve / reject / skip.

Do not use ambiguous “Run” for an action requiring approval.

---

## 9. Highlight synchronization

When an answer references:

- stage → highlight stage;
- transition → highlight path;
- finding → select finding;
- case → open case;
- source row → open source evidence.

Use stable IDs in answer annotations. Do not infer highlight targets from rendered text.

---

## 10. Conversation persistence

Conversation belongs to:

```text
workspace
analysis
optional selection context
run/thread
```

When selection changes:

- preserve conversation;
- clearly label new context;
- do not pretend an old answer was generated for the new selection.

Suggested divider:

> “Context changed to Warehouse handling.”

---

## 11. Safety invariants

Preserve current backend guarantees:

- real email sending: disabled;
- ERP update: disabled;
- DB write: disabled unless it is Traceory’s own application state;
- real RPA: disabled;
- action simulation marked explicitly;
- custom code never executes directly in main runtime;
- external web evidence separated from event-log evidence;
- every action and answer path auditable in runtime trace.
