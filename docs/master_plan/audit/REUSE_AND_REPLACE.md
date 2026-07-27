# Phase 0: Reuse And Replace Decisions

## Reuse

| Need | Reuse | Reason |
| --- | --- | --- |
| Journey identity and source selections | `JourneyRecord` and `JourneyService` | They already own the multi-file lifecycle. |
| Built event log and provenance | `JourneyService.build_event_log()` | It uses confirmed mappings and preserves source fields. |
| Story metrics | `tools.process_mining_core` | It provides stable ordered events, DFG, variants, starts/ends, and waiting times. |
| Case evidence and filters | Existing log/case services | The backend already owns filter semantics. |
| Persistence | Existing JSON file stores | A database is not justified for the local desktop product. |
| Cache | `AnalysisCache` | One cache implementation is sufficient. |
| Advanced process exploration | Existing Map, Cases, and Variants screens | The Story is a summary layer, not a replacement workbench. |

## Replace only at the integration boundary

| Current element | Limitation | Planned treatment |
| --- | --- | --- |
| `GET /process-draft` | A draft is not an evidence-backed Process Story. | Keep for compatibility; add a separate Story endpoint. |
| `JourneyRecord.first_finding` | One prose string has no stable finding id, evidence references, affected cases, or rank. | Keep it; do not use it as the Story model. |
| Current cache key | It does not automatically encode Journey relationship/step confirmations or Story version. | Add explicit operation/version/confirmation parameters for Story caching. |
| `WorkbenchProvider` / `WorkbenchApp` | They are broad existing integration surfaces. | Add an isolated feature module instead of further concentrating logic. |

## Deliberate non-reuse

`tools.event_log_tools.py` is an agent-facing wrapper with legacy default-log behavior and generic column detection. It must not become the authoritative source for a built Journey Process Story; a Story must use the generated log and its confirmed mapping.

## Do not add

- a second cache class;
- a second runtime or agent pipeline;
- a database or repository abstraction;
- a client-side process-mining implementation;
- a new router or global frontend state library.
