import json
import re
from hashlib import sha256
from typing import Any, Awaitable, Callable, Literal

from pydantic import BaseModel

from process_app.schemas.api_runtime import RuntimeQueryRequest
from process_app.services.analysis_cache import AnalysisCache
from process_app.services.log_service import LogService
from process_app.services.process_story_service import ProcessStoryError, ProcessStoryService
from process_app.services.question_intent import (
    asks_interpretation,
    requires_dedicated_route,
    story_fallback_intent,
)
from process_app.services.runtime_story_evidence import build_selected_story_evidence_catalog
from orchestration.final_answer_context import build_final_answer_evidence_context
from orchestration.final_answer_composer import resolve_grounded_final_answer_from_context
from orchestration.runtime_result_builder import (
    ProcessIntelligenceRuntimeResult,
    assemble_runtime_result,
)
from orchestration.runtime_event_log import RuntimeEventLogger
from orchestration.runtime_evidence_normalizer import merge_runtime_evidence_catalogs
from pi_schemas.evidence import EvidenceRef
from pi_schemas.grounded_claims import grounding_failure_note, grounding_outcome_note
from pi_schemas.multi_agent import MultiAgentDiagnosisAnswer
from pi_schemas.runtime_evidence import RuntimeEvidenceCatalog, RuntimeEvidenceRecord
from tools.process_mining_core import ordered_events


class _GroundedAnswerSnapshot(BaseModel):
    mode: Literal["grounded", "degraded", "insufficient_evidence"]
    final_answer: MultiAgentDiagnosisAnswer
    failure_code: str | None = None
    generated_claim_count: int = 0
    accepted_claim_count: int = 0
    rejected_claim_count: int = 0
    grounding_issue_count: int = 0

async def _single_call_runtime_result(
    request: RuntimeQueryRequest,
    uploaded_log: Any,
    logger: RuntimeEventLogger,
    *,
    model: str,
    ai_enabled: bool,
    selected_story_catalog: RuntimeEvidenceCatalog | None,
    resolve_final_answer: Callable[..., Awaitable[Any]] = resolve_grounded_final_answer_from_context,
) -> ProcessIntelligenceRuntimeResult | None:
    """Interpret deterministic Story evidence with one grounded LLM call."""
    if not ai_enabled or not _eligible_for_single_call(request):
        return None

    catalog = selected_story_catalog
    if catalog is None or not catalog.records:
        try:
            story = ProcessStoryService().get_for_log(
                request.log_id,
                include_ai_priority=False,
            )
        except ProcessStoryError:
            return None
        catalog = _question_story_catalog(story, request.question)
    if not catalog.records:
        return None
    catalog = _enrich_story_catalog_with_source_attributes(catalog, uploaded_log)

    started = logger.started("Runtime started", user_input=request.question)
    initial = MultiAgentDiagnosisAnswer(
        status="answered",
        summary="Interpreting the verified Process Story evidence.",
        confidence="medium",
        execution_trace_id=logger.trace_id,
        analysis_plan={"route": "single_call_grounded"},
        evidence_context={
            "evidence_ids": [record.reference.evidence_id for record in catalog.records],
        },
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=initial,
        evidence_catalog=catalog,
        response_language=request.options.response_language or "English",
    )
    cache = AnalysisCache()
    cache_parameters = _grounded_answer_cache_parameters(
        question=request.question,
        language=request.options.response_language or "English",
        model=model,
        catalog=catalog,
    )
    snapshot = None
    if _supports_analysis_cache(uploaded_log):
        snapshot = cache.get(
            uploaded_log,
            "runtime_grounded_answer",
            cache_parameters,
            _GroundedAnswerSnapshot,
        )
    cache_hit = snapshot is not None
    if snapshot is None:
        resolution = await resolve_final_answer(context, model=model)
        snapshot = _GroundedAnswerSnapshot(
            mode=resolution.mode,
            final_answer=resolution.final_answer,
            failure_code=resolution.failure_code,
            generated_claim_count=getattr(resolution, "generated_claim_count", 0),
            accepted_claim_count=getattr(resolution, "accepted_claim_count", 0),
            rejected_claim_count=getattr(resolution, "rejected_claim_count", 0),
            grounding_issue_count=getattr(resolution, "grounding_issue_count", 0),
        )
        if (
            _supports_analysis_cache(uploaded_log)
            and snapshot.mode in {"grounded", "degraded"}
            and snapshot.failure_code != "provider_failure"
        ):
            cache.set(uploaded_log, "runtime_grounded_answer", cache_parameters, snapshot)
    llm_call_count = 0 if cache_hit else 1
    final_answer = snapshot.final_answer.model_copy(update={
        "execution_trace_id": logger.trace_id,
        "analysis_plan": initial.analysis_plan,
        "evidence_context": initial.evidence_context,
    })
    notes = [
        "single_call_grounded",
        f"llm_call_count={llm_call_count}",
        grounding_outcome_note(snapshot.mode),
    ]
    if cache_hit:
        notes.append("grounded_answer_cache_hit")
    if snapshot.failure_code is not None:
        notes.append(grounding_failure_note(snapshot.failure_code))
    logger.completed(
        "Single-call grounded answer completed",
        parent_event_id=started.event_id,
        route="single_call_grounded",
        evidence_type="event_log",
        output_summary=f"grounding={snapshot.mode}",
        metadata={"llm_call_count": llm_call_count, "cache_hit": cache_hit},
    )
    logger.completed(
        "Runtime completed",
        parent_event_id=started.event_id,
        route="single_call_grounded",
        metadata={"llm_call_count": llm_call_count, "cache_hit": cache_hit},
    )
    return assemble_runtime_result(
        logger=logger,
        export_trace_dir=None,
        user_input=request.question,
        initial_flow_result={
            "route": "single_call_grounded",
            "llm_call_count": llm_call_count,
            "cache_hit": cache_hit,
            "evidence_record_count": len(catalog.records),
        },
        initial_answer=initial,
        final_answer_context=context,
        final_answer=final_answer,
        runtime_status="answered_without_followup",
        notes=notes,
        business_action_executed=False,
        simulation_executed=False,
    )


def _eligible_for_single_call(request: RuntimeQueryRequest) -> bool:
    active_filter = request.filter_context.model_dump(exclude_defaults=True, exclude_none=True)
    if request.options.web_evidence_mode == "required" or (
        active_filter and active_filter != {"preset": "all"}
    ):
        return False
    return not requires_dedicated_route(request.question) and asks_interpretation(request.question)


def _supports_analysis_cache(uploaded_log: Any) -> bool:
    return all(
        hasattr(uploaded_log, attribute)
        for attribute in (
            "content_hash", "log_id", "column_mapping", "structure_fingerprint", "process_context"
        )
    )


def _grounded_answer_cache_parameters(
    *,
    question: str,
    language: str,
    model: str,
    catalog: RuntimeEvidenceCatalog,
) -> dict[str, Any]:
    scrubbed = _scrub_runtime_identity(catalog.model_dump(mode="json"))
    evidence_fingerprint = sha256(
        json.dumps(scrubbed, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()
    return {
        "contract_version": 1,
        "question": " ".join(question.casefold().split()),
        "language": language,
        "model": model,
        "evidence_fingerprint": evidence_fingerprint,
    }


def _scrub_runtime_identity(value: Any) -> Any:
    if isinstance(value, list):
        return [_scrub_runtime_identity(item) for item in value]
    if isinstance(value, dict):
        return {
            key: _scrub_runtime_identity(item)
            for key, item in sorted(value.items())
            if key not in {
                "evidence_id", "generated_log_id", "journey_id", "source_log_id", "source_filename"
            }
        }
    return value


def _question_story_catalog(story: Any, question: str) -> RuntimeEvidenceCatalog:
    """Keep the one-call prompt small: the best matching finding plus one alternative."""
    if not story.findings:
        if story_fallback_intent(question, active_finding_id=None) != "terminal_outcome":
            return RuntimeEvidenceCatalog(
                warnings=["The Process Story has no finding that supports this question."]
            )
        catalog = build_selected_story_evidence_catalog(
            story=story,
            include_all_findings=True,
        )
        matching = [
            record
            for record in catalog.records
            if any(
                context.get("context_type") == "terminal_outcome"
                and str(context.get("outcome_value", "")).casefold() in question.casefold()
                for context in record.payload.get("contexts", [])
            )
        ]
        comparison = [record for record in catalog.records if record not in matching]
        return RuntimeEvidenceCatalog(
            records=([*matching, *comparison[:5]] if matching else catalog.records[:10]),
            warnings=catalog.warnings,
        )
    tokens = {
        token
        for token in re.findall(r"[a-z0-9]+", question.casefold())
        if len(token) > 3
        and token not in {
            "what", "where", "when", "which", "why", "does", "this", "that",
            "from", "with", "have", "most", "more", "should", "could", "would",
        }
    }
    if {"slow", "slower", "delay", "delayed", "bottleneck"} & tokens:
        tokens.update({"wait", "waiting", "duration"})
    scored = []
    for finding in story.findings:
        text = f"{finding.finding_type} {finding.title} {finding.observed_fact}".casefold()
        score = sum(token in text for token in tokens)
        scored.append((score, finding.rank_score, finding))
    matches = [item[2] for item in sorted(scored, key=lambda item: (item[0], item[1]), reverse=True) if item[0] > 0]
    if not matches:
        if story_fallback_intent(question, active_finding_id=None) != "priority":
            return RuntimeEvidenceCatalog()
        priority_id = story.priority_finding_id
        matches = [
            next(
                (finding for finding in story.findings if finding.finding_id == priority_id),
                max(story.findings, key=lambda finding: finding.rank_score, default=None),
            )
        ]
    catalogs = [
        build_selected_story_evidence_catalog(
            story=story,
            active_finding_id=finding.finding_id,
        )
        for finding in matches[:2]
        if finding is not None
    ]
    return merge_runtime_evidence_catalogs(*catalogs) if catalogs else RuntimeEvidenceCatalog()


def _enrich_story_catalog_with_source_attributes(
    catalog: RuntimeEvidenceCatalog,
    uploaded_log: Any,
) -> RuntimeEvidenceCatalog:
    try:
        frame = LogService().read_frame(uploaded_log)
    except (AttributeError, OSError, TypeError, ValueError, KeyError):
        return catalog
    if "source_row_number" in frame.columns:
        row_numbers = frame["source_row_number"]
    else:
        row_numbers = range(uploaded_log.source_row_offset, uploaded_log.source_row_offset + len(frame))
    rows = {
        int(row_number): row
        for row_number, (_, row) in zip(row_numbers, frame.iterrows())
    }
    excluded = {
        "case_id", "activity", "timestamp", "resource", "source_file",
        "source_log_id", "source_row_number",
    }
    records = []
    for record in catalog.records:
        row_number = record.reference.source_row_number
        row = rows.get(row_number) if row_number is not None else None
        if row is None or record.origin != "process_story" or not isinstance(record.payload, dict):
            records.append(record)
            continue
        attributes = {
            str(column): str(value)
            for column, value in row.items()
            if str(column).casefold() not in excluded
            and value is not None
            and str(value).strip()
            and str(value).casefold() != "nan"
        }
        payload = {**record.payload, "source_attributes": dict(list(attributes.items())[:8])}
        records.append(record.model_copy(update={"payload": payload}))
    segment_record = _terminal_segment_record(frame, uploaded_log)
    if segment_record is not None:
        records.append(segment_record)
    return RuntimeEvidenceCatalog(records=records, warnings=catalog.warnings)


def _terminal_segment_record(frame: Any, uploaded_log: Any) -> RuntimeEvidenceRecord | None:
    required = {"case_id", "activity", "timestamp"}
    if not required.issubset(frame.columns):
        return None
    terminal = ordered_events(frame).groupby("case_id", sort=False).tail(1)
    excluded = {
        "case_id", "activity", "timestamp", "source_file",
        "source_log_id", "source_row_number", "_source_order", "_ts",
    }
    attributes = [
        column
        for column in terminal.columns
        if str(column).casefold() not in excluded
        and 1 < terminal[column].nunique(dropna=True) <= 20
    ][:8]
    if not attributes:
        return None
    distributions = {}
    for column in attributes:
        rows = terminal.dropna(subset=[column]).groupby([column, "activity"]).size()
        distributions[str(column)] = [
            {"value": str(value), "outcome": str(outcome), "case_count": int(count)}
            for (value, outcome), count in rows.items()
        ]
    indistinguishable = []
    no_outcome_difference = []
    for index, left in enumerate(attributes):
        distributions_by_value = []
        for _, rows in terminal.groupby(left):
            counts = rows["activity"].value_counts(normalize=True).sort_index()
            distributions_by_value.append(tuple((str(key), round(float(value), 8)) for key, value in counts.items()))
        if len(distributions_by_value) > 1 and len(set(distributions_by_value)) == 1:
            no_outcome_difference.append(str(left))
        for right in attributes[index + 1:]:
            pairs = terminal[[left, right]].dropna().drop_duplicates()
            if (
                len(pairs) == terminal[left].nunique(dropna=True)
                == terminal[right].nunique(dropna=True)
            ):
                indistinguishable.append({"attributes": [str(left), str(right)]})
    digest = sha256(f"{uploaded_log.log_id}|terminal-segments".encode()).hexdigest()[:12]
    return RuntimeEvidenceRecord(
        reference=EvidenceRef(
            evidence_id=f"runtime-terminal-segments-{digest}",
            source_type="event_log",
            label="Final outcomes by recorded attribute",
            source_log_id=uploaded_log.log_id,
            source_filename=uploaded_log.original_filename,
            value=f"{terminal['case_id'].nunique()} cases",
        ),
        origin="process_tool",
        tool_name="get_terminal_outcome_segments",
        evidence_key="terminal_outcome_segments",
        payload={
            "total_case_count": int(terminal["case_id"].nunique()),
            "distributions": distributions,
            "indistinguishable_attribute_groups": indistinguishable,
            "attributes_with_no_outcome_difference": no_outcome_difference,
        },
    )
