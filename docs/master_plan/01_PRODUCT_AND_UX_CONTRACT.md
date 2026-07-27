# Product and UX Contract

> Implementation binding: this contract governs incremental migration of the
> current Journey-based Workbench. It does not authorize a second analysis
> system, removal of working advanced views, or LLM-generated process facts.
> Every change must also satisfy the repository Feature Admission Test:
> process-first, plain-language, evidence-grounded, useful without AI, and
> understandable by spreadsheet users without process-mining expertise.

## 1. Core user problem

The target user has work data distributed across spreadsheets or CSV exports but does not know:

- which files belong to the same business flow;
- what a case, activity, timestamp, variant, or bottleneck means;
- which metric deserves attention;
- whether an AI conclusion is grounded in actual rows;
- what to inspect or change first.

The interface must not require process-mining vocabulary to begin.

---

## 2. Target user outcome

After the first successful analysis, a user should be able to say:

> “I can see how this work normally moves, where it gets stuck or repeats, which real items are affected, and what I should investigate first.”

The user does not need to be able to say:

> “I configured the case ID, activity classifier, lifecycle transition, and performance metric.”

---

## 3. Primary emotional arc

```text
Confusion
→ Discovery
→ Verification
→ Understanding
→ Decision
```

Every primary screen must serve one of these states.

| State | User question | Product response |
|---|---|---|
| Confusion | “What is in these files?” | Read, profile, connect, and explain scope |
| Discovery | “What is happening?” | Show simplified process and top findings |
| Verification | “Is this real?” | Show metrics, affected cases, source rows |
| Understanding | “Why might this happen?” | Contextual agent explanation with evidence |
| Decision | “What should I do next?” | Prioritized investigation or safe action proposal |

---

## 4. Product principles

### P1. Process first

The process story is the main visual object. It is not placed inside a secondary Map tab.

### P2. Meaning before metrics

Do not show disconnected KPI cards such as:

```text
Cases 500
Events 6,630
Variants 42
```

Prefer:

```text
125 of 500 requests were approved.
101 requests waited longer than the usual range.
269 requests returned to an earlier step.
```

### P3. Progressive evidence

The detail hierarchy is fixed:

```text
Whole process
→ Stage
→ Finding
→ Affected cases
→ Case timeline
→ Source file and source row
```

Do not expose all layers simultaneously.

### P4. Agent in context

The agent is not a separate destination. The agent receives the current selection:

- process;
- stage;
- edge;
- finding;
- case;
- source row;
- time filter.

### P5. Observation and interpretation are separate

Every finding must distinguish:

- `observed_fact`: deterministic result;
- `interpretation`: possible meaning;
- `limitations`: what the data cannot establish.

Bad:

> One order was not paid.

Good:

> No matching payment record was found for one order. The payment may be missing, stored elsewhere, or unmatched.

### P6. Confidence is visible

The system must expose confidence whenever it infers:

- process perspective;
- file relationship;
- case identifier;
- activity field;
- timestamp;
- stage grouping;
- interpretation.

### P7. No fabricated process

When a process cannot be reconstructed, show a diagnostic state and request a minimal correction.

### P8. Decision, not automation theater

The first action layer is:

- investigate;
- compare;
- save;
- assign;
- export;
- monitor in a future dataset;
- simulate.

Real external writes remain out of scope unless separately designed and approved.

---

## 5. Information-language rules

### Use business language

| Avoid | Prefer |
|---|---|
| Case | Order, request, ticket, claim, item |
| Activity | Step, action, status change |
| Variant | Common route, flow pattern |
| Edge | Transition, movement |
| Throughput time | Total completion time |
| Conformance deviation | Different or incomplete route |
| Event log | Work history |
| Case ID | Order number, request number, item identifier |

Technical terms may appear in Advanced Details with a short definition.

### Sentence pattern for findings

```text
[Observed subject] + [measurable behavior] + [scope or comparison]
```

Examples:

- “22 orders waited at warehouse processing for more than 18 hours.”
- “14 requests returned from review to data entry at least once.”
- “A completion record was not found for 6 tickets.”

### Severity language

| Internal level | User-facing language |
|---|---|
| info | Worth knowing |
| notice | Review |
| warning | Needs attention |
| critical | Check first |

Do not use “critical” solely because a number is high. Critical requires an explicit rule, severe outlier, or user-defined policy.

---

## 6. Navigation contract

Primary navigation:

1. `Home`
2. `Process`
3. `Files`

Global functions:

- `Ask` is available from the Process screen and a keyboard shortcut.
- Settings, export, advanced analysis, and account controls live in utility menus.
- Statistics, Cases, Actions, and Artifacts are not primary navigation items.

Legacy screens may remain reachable under:

```text
Process
→ More
→ Advanced analysis
```

until migration is complete.

---

## 7. Product non-goals for this redesign

This redesign does not include:

- object-centric process mining as a complete general solution;
- automatic integration with every ERP;
- real RPA execution;
- collaborative workflow assignment;
- enterprise RBAC implementation;
- custom visualization builder;
- arbitrary dashboard creation;
- fully autonomous root-cause claims;
- unrestricted code generation.

---

## 8. Success criteria

The redesign succeeds when a first-time non-expert can:

1. upload a supported dataset;
2. understand what Traceory thinks the work represents;
3. confirm or correct the perspective;
4. identify the top issue without opening a separate Statistics page;
5. inspect affected cases;
6. reach an original row;
7. ask a contextual question;
8. distinguish fact from interpretation.

Target usability test:

- 5 representative users;
- at least 4 complete steps 1–6 without verbal guidance;
- median time to first finding under 3 minutes on the benchmark dataset;
- no participant must define “case ID” to succeed.
