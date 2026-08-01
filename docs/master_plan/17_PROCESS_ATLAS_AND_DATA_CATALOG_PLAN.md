# Process Atlas and Data Catalog Plan

## 1. Product outcome

Traceory must help a spreadsheet user answer three questions:

1. What work processes may exist across these files?
2. Which files and fields support each process?
3. What data is missing before a requested process can be shown reliably?

The default experience is a list of **possible processes**, not a database
diagram. File relationships explain and validate a selected process; they are
not the product's starting point.

This plan extends the existing Journey, upload, relationship suggestion,
Process Story, and Advanced Workbench paths. It does not create a parallel
analysis system.

## 2. Design philosophy

### Process candidates before file topology

Raw lineage canvases are useful to specialists but quickly become cluttered.
Microsoft Purview limits lineage depth, supports focus, and lets users hide
unrelated assets. Obsidian provides a Local Graph that starts from the active
item and expands by depth. Traceory should follow the same focus model:

- show one selected process and its supporting files;
- dim or omit unrelated files;
- expand one relationship depth at a time;
- keep the full file graph under `How Traceory connected this`.

### Purpose-built views instead of a wall of cards

Airtable's Interface Designer exists because an organized data layer can
still overwhelm end users; it exposes smaller, task-specific portions. The
Traceory shell should therefore use:

- a compact process list on the left;
- one continuous process workspace in the center;
- one contextual evidence drawer on the right;
- rows, dividers, whitespace, and restrained color instead of nested cards;
- cards only for a genuinely selectable repeated item.

### Progressive disclosure without hiding required information

The first view shows the process name, confidence, included files, and one
next action. Join cardinality, sample values, unmatched rows, and formulas are
secondary details. Required warnings and missing data remain visible; they
must not be hidden in a disclosure.

### Visual language

- neutral workspace background and a white unframed canvas;
- navy for confirmed structure;
- green for reliable input;
- amber for a question or missing evidence;
- red only for unreadable or contradictory input;
- solid edges for confirmed relationships;
- dashed edges for suggested relationships;
- an empty slot with a plus icon for required missing data;
- no decorative gradients, node clouds, or dashboard-style card grids.

## 3. Deterministic and AI boundaries

Deterministic code owns:

- file hash, type, encoding, delimiter, header status, row and column counts;
- field types, null rate, uniqueness, example values, and date ranges;
- shared-value overlap, key candidates, cardinality, and unmatched records;
- process metrics, affected cases, and source provenance;
- whether enough evidence exists to build a process.

AI may:

- give files and fields plain-language business labels;
- propose semantic roles, case identifier hypotheses, and relationship
  hypotheses for deterministic validation;
- describe a supported process candidate;
- explain why a relationship may matter;
- translate a data gap into a user-friendly request;
- suggest a process the user might want to investigate.

AI proposals are never evidence by themselves. A proposed join, case
identifier, timestamp, activity, or process is shown as supported only after
the deterministic validator confirms source columns, overlapping values,
safe cardinality, dated history, and source provenance. Metrics and affected
cases remain fully deterministic.

## 4. Target experience

```text
Add files
-> Traceory reads their structure
-> Possible processes
   - Order to payment
   - Purchase to receipt
   - Work order to completion
-> Select one process
-> Process Story
-> How the files connect
-> Missing data and smallest next action
```

If no process is supportable:

```text
No reliable process yet
Need: one item identifier + at least two dated work steps
Found: Order ID in Orders.xlsx
Missing: a payment or completion date connected by Order ID
```

The wording requests evidence, not a guessed filename.

## 5. Data concepts

Reuse existing log and Journey identifiers. Add concepts only when their
phase begins:

- `Source profile`: one uploaded file and its structural facts.
- `Relationship candidate`: an evidence-scored connection between two fields.
- `Process candidate`: a user-recognizable process supported by files,
  relationships, and dated steps.
- `Data gap`: the smallest missing field or relationship required to support
  a requested process.

Do not introduce a graph database. Existing JSON persistence is sufficient
until measured catalog size or query latency proves otherwise.

## 6. Delivery phases

### P1 - Read files truthfully

- detect common CSV delimiters and Windows text encoding;
- detect whether a header exists;
- never discard the first data row when a header is absent;
- expose the detected structure in the import review;
- preserve XLSX behavior;
- stop with an actionable warning when structure cannot be trusted.

Acceptance:

- comma, semicolon, tab, UTF-8, CP1252, headerless, empty, and XLSX samples
  are classified without silent data loss;
- upload metadata and the analysis reader use the same interpretation;
- no AI is called.

### P2 - Build reusable source profiles

- persist field type, null rate, uniqueness, date range, and safe examples;
- classify likely identifier, date, status, amount, and descriptive fields;
- reuse profiles by content hash;
- flag empty, binary-like, reference-only, and sensitive-looking files.

### P3 - Build the relationship map

- compare plausible identifier fields only;
- score shared-value coverage and cardinality;
- reject or warn on unsafe many-to-many flattening;
- let the user confirm, reject, or correct a suggestion;
- retain source evidence for every edge.

### P4 - Propose processes and gaps

- group related files into evidence-backed process candidates;
- derive dated steps through the existing Journey path;
- rank candidates by evidence completeness, not LLM confidence;
- report missing identifiers, dates, or histories in plain language.

### P5 - Deliver the Process Atlas UI

- process candidates are the primary master list;
- selected process occupies the main canvas;
- supporting files and missing data form a quiet side rail;
- focused relationship view uses the existing graph capability;
- render a process-focused knowledge graph with process, file, and missing-data
  nodes; confirmed relationships use solid edges and unverified hypotheses use
  dashed edges;
- select one of at most five ranked process candidates to focus the graph;
- allow export to an image, while keeping the default graph interactive;
- full topology remains Advanced;
- responsive layouts become stacked master-detail, not a squeezed graph.

### P6 - Add grounded AI assistance

- add one `Data Relationship Specialist` role using the configured model;
- give the specialist compact cached file profiles rather than complete
  spreadsheets;
- expose read-only MCP tools for source-profile retrieval, relationship
  hypothesis validation, and process-hypothesis scoring;
- let the specialist propose case identifiers, relationships, and process
  combinations that the deterministic validator then accepts or rejects;
- rank at most five distinct candidates by deterministic evidence score, never
  by model confidence;
- label validated candidates and explain gaps from profile evidence;
- let users ask for a desired process;
- return the exact fields and relationships still needed;
- cache by file hashes, profile version, language, and model;
- remain fully usable without an API key.

Optional web retrieval may explain industry terminology or provide a reference
process model. It must be explicitly enabled, cached separately, labelled as
external context, and must never increase a relationship or process evidence
score for the user's files.

### P7 - Acceptance with messy business files

- validate the `access_workbench` corpus by process cluster rather than by
  uploading all files into one process;
- cover sales, purchasing, manufacturing, inventory, and HR candidates;
- verify unsupported reference, empty, and sensitive files are explained;
- run desktop, tablet, mobile, keyboard, German, and 200% zoom checks.

## 7. References

- [Obsidian Graph view](https://obsidian.md/help/plugins/graph): local graph,
  depth control, filters, focus, and link display controls.
- [Microsoft Power BI data lineage](https://learn.microsoft.com/en-us/power-bi/collaborate-share/service-data-lineage):
  upstream/downstream context and focus on related artifacts.
- [Microsoft Purview lineage guide](https://learn.microsoft.com/en-us/purview/data-gov-classic-lineage-user-guide):
  limited default depth, filtering, zoom-to-fit, and column-level evidence.
- [Airtable Interface Designer](https://support.airtable.com/docs/getting-started-with-airtable-interface-designer):
  task-specific views over an otherwise overwhelming data layer.
- [GOV.UK Details component](https://design-system.service.gov.uk/components/details/):
  disclose optional detail while keeping information most users need visible.

## 8. Change gate

Every phase must pass the Product Principles Feature Admission Test. Stop if a
change makes a raw relationship graph, technical schema editor, or AI guess
the primary workflow.
