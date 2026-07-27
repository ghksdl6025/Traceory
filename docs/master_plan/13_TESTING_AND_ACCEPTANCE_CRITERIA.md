# Testing and Acceptance Criteria

## 1. Repository baseline

At plan revision time:

- `pytest --collect-only` reports 237 tests;
- frontend validation command is `npm.cmd run build`;
- no frontend lint or component-test command exists.

Counts are observations, not release contracts. The contract is that all
currently collected tests pass and no test disappears unintentionally.

## 2. Test order

Use the smallest check that proves the current micro-phase:

1. pure algorithm test;
2. Pydantic/API contract test;
3. focused process_app integration test;
4. full pytest;
5. frontend production build when frontend files change;
6. browser visual review when UI changes.

Do not run or add live OpenAI calls to default tests. Do not require a
manually running MCP server for default tests.

## 3. Contract tests

Process Story tests cover:

- fixture validates against Pydantic;
- JSON uses snake_case;
- required IDs are `journey_id` and `generated_log_id`;
- list defaults are independent;
- ready and degraded states validate;
- unsupported finding types fail;
- source evidence resolves to stored IDs, not arbitrary paths;
- frontend adapter consumes the same fixture.

No `/api/analyses` contract test should exist.

## 4. Algorithm tests

### Rework

- repeated activity case IDs are exact;
- `A → B → A` case IDs are exact;
- single occurrence does not count;
- repeated events preserve source-row references;
- existing public detector behavior remains compatible.

### Long wait

- normal data creates no finding;
- clear statistical outliers are selected;
- SLA breach is independent from statistical threshold;
- negative/null/unparsable waits are excluded and counted;
- fewer than five observations returns a limitation;
- median/IQR zero does not create a false finding;
- output ordering is stable.

### Ranking

- impact, magnitude, and confidence use documented formulas;
- ties use stable deterministic ordering;
- rank score remains within `[0, 1]`;
- changing prose does not change ranking.

`incomplete_path` tests are deferred with the implementation.

## 5. API tests

Add focused tests under `tests/process_app/`:

- missing Journey returns structured 404;
- unbuilt Journey returns structured 409;
- built Journey returns Process Story;
- repeated request uses equivalent cached response;
- source log change invalidates cache;
- duration unavailable returns degraded story;
- existing Journey/log/runtime endpoints remain unchanged;
- affected finding cases are retrievable through existing case APIs.

Use `tmp_path` and monkeypatch stores. Do not write test artifacts to real
`data/` or `logs/`.

## 6. Frontend checks

Until a frontend test runner is deliberately added:

- TypeScript compilation is the contract check;
- backend fixture is imported or represented by a checked TypeScript fixture;
- browser review covers interaction and visual states.

Required states:

- loading;
- ready;
- degraded;
- empty;
- failed;
- selected stage;
- selected finding;
- keyboard focus;
- no duration;
- long translated text.

Do not add Vitest and Testing Library in an unrelated implementation phase.
If regression frequency justifies them, add the test runner in its own small
decision and setup phase.

## 7. End-to-end benchmark

Use the existing repository sample logs and multi-file demo after confirming
their mappings. For each benchmark:

1. upload or load the log;
2. confirm mapping/relationship/steps;
3. build Journey;
4. fetch Process Story;
5. open priority finding;
6. open one affected case;
7. verify source provenance;
8. ask one contextual question without live web evidence;
9. open advanced DFG;
10. return using browser Back.

Expected:

- no fabricated stage or SLA;
- no disconnected finding;
- no whole-page desktop scroll;
- no essential text below 12 px;
- advanced map remains reachable;
- Agent failure does not block deterministic story use.

## 8. Visual acceptance

Capture at:

```text
1440 × 900
1024 × 768
390 × 844
```

Verify:

- 4–8 stages are readable without manual zoom;
- start/end and direction are obvious;
- priority finding is visible without opening technical panels;
- hover information is also keyboard accessible;
- drawers do not clip or overlap;
- German strings do not overflow;
- loading states are independent for story, context, and inspector.

Screenshot review complements behavior tests; it does not replace them.

## 9. Accessibility acceptance

- semantic buttons and headings;
- visible focus;
- no color-only meaning;
- keyboard-selectable stages/findings;
- Escape closes the current progressive panel;
- screen-reader process summary;
- reduced-motion support;
- 200% browser zoom remains operable;
- minimum target size 40 px where practical;
- error messages identify recovery actions.

## 10. Performance acceptance

Measure before optimizing. Record machine, data size, cold/warm cache, and
command.

Initial targets:

- cached Process Story response under 500 ms on sample data;
- uncached story does not duplicate file parsing;
- selection changes trigger no backend rebuild;
- advanced DFG loads only when requested;
- background Agent polling stops at completed/failed;
- cache invalidates on content, mapping, relationship, stage, SLA, or
  algorithm-version change.

## 11. Release gates

### Gate A — Contract preview

- schemas and fixture;
- no visible default change;
- full pytest and frontend build pass.

### Gate B — Opt-in Process Story

- `experience=story`;
- deterministic stage/transition display;
- ready/degraded/error states;
- advanced Workbench still available.

### Gate C — Evidence alpha

- long-wait and rework findings;
- affected cases and source provenance;
- contextual Ask uses existing runtime;
- accessibility and screenshot checks pass.

### Gate D — Default experience

- benchmark scenarios pass;
- no unresolved blocker in decision log;
- current Workbench demoted to Advanced, not deleted;
- rollback to current default remains one small change.

## 12. Required verification commands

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

Report commands exactly. Never claim lint, component tests, live MCP, live
OpenAI, or browser checks ran when they did not.
