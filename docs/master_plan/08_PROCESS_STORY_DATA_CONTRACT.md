# Process Story Data Contract

## 1. Repository binding

`ProcessStory` is a backend-owned projection of the existing Journey and its
generated event log. It is not a replacement for `JourneyRecord`, a raw DFG,
or `ProcessIntelligenceRuntimeResult`.

Canonical identifiers:

- `journey_id`: analysis session and Process Story owner;
- `log_ids`: source uploads;
- `generated_log_id`: canonical event log produced by the Journey;
- `run_id`: one contextual Agent execution;
- `conversation_id`: Agent conversation.

Do not introduce `analysis_id`.

Backend JSON uses the repository's existing `snake_case` convention.
TypeScript may expose camelCase only through an explicit frontend adapter.

## 2. Top-level contract

```python
class ProcessStory(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    journey_id: str
    generated_log_id: str
    title: str
    summary: str
    lifecycle_status: Literal["building", "ready", "degraded", "failed"]
    perspective: ProcessPerspective
    scope: ProcessScope
    confidence: ConfidenceAssessment
    stages: list[ProcessStage]
    transitions: list[ProcessTransition]
    findings: list[ProcessFinding]
    priority_finding_id: str | None = None
    suggested_questions: list[SuggestedQuestion] = []
    limitations: list[Limitation] = []
    provenance: StoryProvenance
    generated_at: str
```

The first implementation must add list defaults with `Field(default_factory=...)`.

## 3. Perspective and scope

```python
class ProcessPerspective(BaseModel):
    case_label: str
    case_id_source: str
    activity_source: str
    timestamp_source: str
    confirmed_by_user: bool

class ProcessScope(BaseModel):
    source_log_ids: list[str]
    case_count: int
    event_count: int
    start_at: str | None = None
    end_at: str | None = None
```

Values must come from confirmed Journey steps, persisted log mappings, and
deterministic profile calculations.

## 4. Stage and transition

```python
class ProcessStage(BaseModel):
    stage_id: str
    label: str
    activity_names: list[str]
    position: int
    case_count: int
    event_count: int
    median_duration_seconds: float | None = None
    is_start: bool = False
    is_end: bool = False
    grouping_source: Literal["deterministic", "agent_proposed", "user_confirmed"]

class ProcessTransition(BaseModel):
    transition_id: str
    source_stage_id: str
    target_stage_id: str
    case_count: int
    event_count: int
    median_waiting_seconds: float | None = None
```

The primary story prefers 4–8 stages. More than 9 ungrouped stages produces a
degraded story and a link to the existing advanced map. Agent-proposed groups
remain proposals until confirmed.

## 5. Finding

```python
class ProcessFinding(BaseModel):
    finding_id: str
    finding_type: Literal["long_wait", "rework"]
    title: str
    observed_fact: str
    interpretation: str | None = None
    severity: Literal["notice", "important", "urgent"]
    rank_score: float
    confidence: ConfidenceAssessment
    affected_case_count: int
    affected_case_ids: list[str]
    stage_ids: list[str]
    evidence_refs: list[EvidenceRef]
    limitations: list[str] = []
```

Only `long_wait` and `rework` are in the first implementation. Add
`incomplete_path` only after terminal-state and ongoing-case rules are
explicitly confirmed.

## 6. Confidence

```python
class ConfidenceAssessment(BaseModel):
    level: Literal["low", "medium", "high"]
    score: float
    reasons: list[str]
```

Confidence is deterministic. An Agent may explain it but cannot change it.

## 7. Evidence and source rows

```python
class EvidenceRef(BaseModel):
    evidence_id: str
    source_type: Literal[
        "event_log",
        "process_documentation",
        "external_web",
        "user_confirmation",
    ]
    label: str
    source_log_id: str | None = None
    case_id: str | None = None
    source_filename: str | None = None
    source_row_number: int | None = None
    event_index: int | None = None
    value: str | float | int | bool | None = None
```

The generated Journey event log already carries source file, row, and column
provenance. Story code must preserve those references rather than storing
natural-language evidence alone. External web evidence never proves an
internal event-log fact.

## 8. Suggested questions and actions

```python
class SuggestedQuestion(BaseModel):
    question_id: str
    label: str
    question: str
    finding_id: str | None = None
    stage_id: str | None = None

class SuggestedAction(BaseModel):
    label: str
    reason: str
    requires_approval: bool
    simulation_only: bool = True
```

Questions are derived from available deterministic findings. Actions retain
the existing approval and simulation-only boundaries.

## 9. API binding

Reuse existing lifecycle endpoints:

```http
POST /api/logs/upload
POST /api/journeys
GET  /api/journeys/{journey_id}
GET  /api/journeys/{journey_id}/relationship-suggestions
POST /api/journeys/{journey_id}/relationship
GET  /api/journeys/{journey_id}/step-suggestions
POST /api/journeys/{journey_id}/steps
POST /api/journeys/{journey_id}/build
GET  /api/journeys/{journey_id}/process-draft
```

Add only the missing story endpoint:

```http
GET /api/journeys/{journey_id}/process-story
```

Use existing detail endpoints where possible:

```http
GET /api/logs/{generated_log_id}/cases
GET /api/logs/{generated_log_id}/cases/{case_id}
GET /api/logs/{generated_log_id}/process-map
POST /api/runtime/query
GET /api/runs/{run_id}
```

Add a source-row endpoint only when a finding UI actually needs it and the
Journey provenance cannot be returned safely in the story response.

## 10. Versioning and cache identity

Persist or cache the story using:

```text
schema_version
journey_id
generated_log_content_hash
confirmed_steps_fingerprint
confirmed_relationships_fingerprint
finding_algorithm_version
stage_grouping_version
```

A schema or algorithm version change invalidates the cached story. Selection,
open drawer, zoom, and other UI-only changes do not rebuild it.

## 11. First-slice acceptance

- one `ProcessStory` fixture validates in Python;
- its JSON is consumed through a typed frontend adapter;
- no `/api/analyses` route exists;
- no existing Journey or runtime response changes;
- long-wait and rework findings contain machine-resolvable evidence;
- missing duration returns a degraded story rather than fabricated metrics.
