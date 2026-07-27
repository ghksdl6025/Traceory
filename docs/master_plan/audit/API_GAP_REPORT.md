# Phase 0: API Gap Report

## Current APIs relevant to Process Story

- Journey lifecycle: `POST /api/journeys`, relationship suggestion/confirmation, step suggestion/confirmation, build, and `GET /api/journeys/{journey_id}/process-draft`.
- Generated-log analysis: log profile, process map, cases, case detail, variants, variant comparison, and filter options.
- Agent runtime: `POST /api/runtime/query`, run retrieval, and conversations.

## Required missing API

`GET /api/journeys/{journey_id}/process-story` is not implemented. It should return the canonical evidence-backed summary for an already built Journey.

Expected error behavior:

- `404`: Journey does not exist.
- `409`: Journey is not built or its generated log is unavailable.
- `422`: a confirmed mapping is invalid for a Story calculation.
- Missing duration evidence is a degraded Story result, not a server error.

## Contract gaps to close in later micro-phases

1. Define the Story response schema and its evidence/reference types.
2. Replace reliance on prose-only `first_finding` with structured finding identifiers, rankings, and evidence references.
3. Key cached Story results by Journey identity, generated-log content, confirmed Journey configuration, and Story algorithm version.
4. Keep source-row drill-down optional until the existing provenance fields are proven insufficient.
5. Let B5 pass explicit active Journey/filter context to the runtime; do not infer it from browser state.

## Contract guardrails

- JSON fields stay `snake_case`.
- `journey_id` identifies the Journey; `generated_log_id` identifies the derived event log.
- Frontend requests pass IDs, never file paths.
- External web evidence remains contextual and cannot prove internal event-log findings.
