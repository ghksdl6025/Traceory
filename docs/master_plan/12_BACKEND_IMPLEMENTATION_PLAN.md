# Backend Implementation Plan

## 1. Current repository binding

Preserve and reuse:

```text
src/process_app/api/journeys.py
src/process_app/api/logs.py
src/process_app/api/runtime.py
src/process_app/api/runs.py
src/process_app/services/journey_service.py
src/process_app/services/log_profile_service.py
src/process_app/services/process_map_service.py
src/process_app/services/analysis_cache.py
src/process_app/storage/file_store.py
src/orchestration/process_intelligence_runtime.py
src/tools/process_mining_core.py
src/tools/event_log_tools.py
```

`JourneyRecord` and `journey_id` are canonical. `generated_log_id` identifies
the canonical event log. `run_id` remains an Agent execution ID.

Do not add:

- `analysis_id`;
- `/api/analyses`;
- another runtime;
- repository interfaces over the current JSON store;
- a database;
- another cache;
- a generic job framework.

## 2. Minimal new backend surface

First slice:

```text
src/process_app/schemas/api_process_story.py
src/process_app/services/process_story_service.py
```

Add one route to the existing Journey router:

```http
GET /api/journeys/{journey_id}/process-story
```

Add a separate finding module only when long-wait and rework code makes
`process_story_service.py` materially hard to read. Do not scaffold it first.

## 3. Story versus runtime

`ProcessStoryService`:

- loads a built Journey;
- resolves `generated_log_id`;
- reads confirmed mappings and provenance;
- derives deterministic stages, transitions, findings, ranking, confidence,
  and suggested questions;
- caches the serializable Process Story.

Existing Process Intelligence runtime:

- answers contextual questions;
- uses process/document/web evidence;
- handles follow-up routes;
- keeps approvals and execution simulation-only.

The story service never calls an LLM to calculate facts. The runtime does not
recalculate Process Story metrics.

## 4. Build pipeline

```python
def get_process_story(journey_id: str) -> ProcessStory:
    journey = journey_service.get(journey_id)
    require_built_journey(journey)
    log = log_service.get(journey.generated_log_id)
    cache_key = build_story_cache_key(journey, log)
    if cached := analysis_cache.get(cache_key):
        return ProcessStory.model_validate(cached)

    events = load_canonical_events(log)
    stages = project_confirmed_stages(journey, events)
    transitions = aggregate_transitions(stages, events)
    findings = detect_supported_findings(events, stages)
    story = compose_story(journey, log, stages, transitions, findings)
    analysis_cache.put(cache_key, story.model_dump(mode="json"))
    return story
```

Use actual existing method names when they differ. Do not copy file loading,
timestamp parsing, DFG, variant, or rework code.

## 5. Failure and degraded behavior

Return structured errors through the current FastAPI convention:

```text
404 JOURNEY_NOT_FOUND
409 JOURNEY_NOT_BUILT
409 GENERATED_LOG_NOT_AVAILABLE
422 CONFIRMED_MAPPING_REQUIRED
```

Return a valid degraded Process Story for:

- duration unavailable;
- fewer than five transition samples;
- more than nine ungrouped stages;
- partial provenance;
- one finding detector unavailable while the core story is still valid.

Do not turn missing optional metrics into HTTP 500.

## 6. Finding implementation order

### B1 — Rework adapter

Wrap the existing `detect_rework_loops_core`; add affected case IDs and
evidence references without changing its public behavior.

### B2 — Long-wait detector

Implement the exact statistical and SLA rules in
`09_DISCOVERY_AND_RANKING_ALGORITHMS.md`.

### B3 — Composition and ranking

Compose both finding types, calculate deterministic confidence/rank, and
select one priority finding.

Do not define a `FindingDetector` protocol in B1. Add a shared callable
contract only if B3 has at least two implementations that need common
orchestration and the plain-function approach is measurably awkward.

`incomplete_path` and `unmatched_record` remain deferred.

## 7. Evidence discipline

Each finding persists or returns:

- finding type and algorithm version;
- inputs and threshold;
- affected case IDs;
- aggregate values;
- source event references;
- source log/file/row references when available;
- excluded-row counts;
- limitations.

Natural-language text is display metadata, not the only evidence.

External web evidence remains `external_web`; it cannot be converted into
event-log evidence.

## 8. Contextual Ask integration

Continue using:

```http
POST /api/runtime/query
GET /api/runs/{run_id}
```

The frontend passes:

```json
{
  "log_id": "<generated_log_id>",
  "question": "...",
  "execution_mode": "background",
  "conversation_id": "...",
  "filter_context": {},
  "options": {
    "journey_id": "...",
    "active_stage_id": null,
    "active_finding_id": null,
    "active_case_id": null
  }
}
```

Extend the existing runtime context builder to resolve those IDs. Never trust
frontend-supplied metrics or prose as evidence.

## 9. Persistence and cache

Continue using `JsonFileStore` and `AnalysisCache`.

The cache key includes:

```text
story_schema_version
finding_algorithm_version
stage_grouping_version
journey_id
generated_log_content_hash
confirmed_steps_fingerprint
confirmed_relationships_fingerprint
configured_sla_fingerprint
```

Atomic file writes remain mandatory. Do not add a database migration plan
until concurrent multi-user persistence becomes a demonstrated requirement.

## 10. Execution model

Current decisions:

- Journey build uses its existing execution path;
- Agent queries use existing `BackgroundTasks` and polling;
- Process Story GET computes once and uses the existing cache;
- no WebSocket, SSE, Celery, or job table.

If measured story computation blocks the API for an unacceptable duration,
reuse the existing run/background pattern in a later phase. Do not prebuild
that path.

## 11. Security and safety

- resolve files only through stored IDs;
- never accept an arbitrary source path;
- preserve upload extension and size validation;
- escape user-visible source values in the frontend;
- preserve DPAPI API-key storage behavior;
- preserve validator and process-isolated sandbox boundaries;
- never execute real business actions;
- never auto-register proposed custom code.

## 12. Backend micro-phases

### B0 — Contract only

- add Pydantic story schemas;
- validate one fixture;
- no endpoint and no production behavior change.

### B1 — Read-only story endpoint

- compose stages/transitions from a built Journey;
- return ready/degraded states;
- cache by content and algorithm version.

### B2 — Rework finding

- reuse existing detector;
- add evidence and deterministic ranking;
- add focused tests.

### B3 — Long-wait finding

- add statistical and optional SLA evidence;
- add excluded timestamp limitations;
- add focused tests.

### B4 — Progressive evidence

- connect finding case IDs to existing case endpoints;
- add source-row resolution only if the UI requires information not already
  carried by the response.

### B5 — Contextual Ask

- resolve story selection IDs in the existing runtime context;
- preserve all follow-up and safety behavior.

Each Terra run implements only one micro-phase.

## 13. Backend acceptance

For every micro-phase:

```powershell
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -c "import process_app.main"
```

Acceptance:

- all currently collected tests pass; never hardcode a historic test count;
- no current endpoint contract regresses;
- no core module imports from frontend or scripts;
- no LLM performs metric calculation, case selection, or finding ranking;
- default CLI and desktop behavior remain working;
- generated event-log formats remain compatible.
