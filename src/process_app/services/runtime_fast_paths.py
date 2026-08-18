import json
import re
from hashlib import sha256
from pathlib import Path
from typing import Any

from process_app.schemas.api_runtime import RuntimeQueryRequest
from process_app.services.deterministic_answer_service import answer_deterministically
from process_app.services.deterministic_policy_service import evaluate_policy_compliance
from process_app.services.process_story_service import ProcessStoryError, ProcessStoryService
from process_app.services.question_intent import (
    asks_cause,
    asks_explicit_web,
    asks_internal_policy,
    asks_interpretation,
    asks_policy_compliance,
    asks_prediction,
    asks_unsafe_mutation,
    is_vague_process_question,
    needs_legal_jurisdiction,
    story_fallback_intent,
)
from process_app.services.runtime_failure import (
    classify_runtime_failure_payload,
    runtime_failure_presentation,
)
from process_app.services.runtime_fallbacks import _deterministic_runtime_fallback
from process_app.services.runtime_grounding import (
    _enrich_story_catalog_with_source_attributes,
    _question_story_catalog,
)
from orchestration.final_answer_composer import deterministic_record_text
from orchestration.final_answer_context import build_final_answer_evidence_context
from orchestration.runtime_result_builder import (
    ProcessIntelligenceRuntimeResult,
    assemble_runtime_result,
)
from orchestration.runtime_event_log import RuntimeEventLogger
from pi_schemas.evidence import EvidenceRef
from pi_schemas.grounded_claims import grounding_outcome_from_notes
from pi_schemas.multi_agent import MultiAgentDiagnosisAnswer
from pi_schemas.runtime_evidence import RuntimeEvidenceCatalog, RuntimeEvidenceRecord
from tools.rag_retriever import chunk_markdown_by_heading

def _user_safe_runtime_payload(
    payload: dict[str, Any],
    request: RuntimeQueryRequest,
) -> dict[str, Any]:
    if payload.get("runtime_status") != "failed":
        grounding_outcome = grounding_outcome_from_notes(payload.get("notes") or [])
        payload["inference_status"] = {
            "degraded": "deterministic_fallback",
            "insufficient_evidence": "insufficient_evidence",
            "grounded": "generated",
            None: "generated",
        }[grounding_outcome]
        return payload

    failure_code = classify_runtime_failure_payload(payload)
    user_message, inference_status = runtime_failure_presentation(
        failure_code,
        language=request.options.response_language,
        fallback=_deterministic_runtime_fallback(request),
    )
    payload["final_answer"] = {
        **(payload.get("final_answer") or {}),
        "summary": user_message,
    }
    payload["inference_status"] = inference_status
    payload["failure_code"] = failure_code
    payload["user_message"] = user_message
    return payload


def _deterministic_fast_runtime_result(
    request: RuntimeQueryRequest,
    uploaded_log: Any,
    logger: RuntimeEventLogger,
) -> ProcessIntelligenceRuntimeResult | None:
    """Answer narrow, factual questions locally before starting the agent runtime."""
    active_filter = request.filter_context.model_dump(exclude_defaults=True, exclude_none=True)
    if (
        request.options.web_evidence_mode == "required"
        or (active_filter and active_filter != {"preset": "all"})
    ):
        return None

    try:
        result = answer_deterministically(
            request.question,
            event_log_path=Path(uploaded_log.stored_path).resolve(),
            log_id=uploaded_log.log_id,
            source_filename=uploaded_log.original_filename,
            language=request.options.response_language or "English",
            process_context_summary=(
                uploaded_log.process_context.summary if uploaded_log.process_context else None
            ),
            process_context_source=(
                uploaded_log.process_context.source if uploaded_log.process_context else None
            ),
        )
    except (OSError, ValueError, KeyError):
        return None
    if result is None:
        return None

    started = logger.started("Runtime started", user_input=request.question)

    records = [
        RuntimeEvidenceRecord(
            reference=reference,
            origin="process_tool",
            tool_name=result.tool_name or "local_concept_dictionary",
            evidence_key=result.evidence_key or result.intent,
            payload=result.payload,
        )
        for reference in result.evidence_refs
    ]
    catalog = RuntimeEvidenceCatalog(records=records)
    answer = MultiAgentDiagnosisAnswer(
        status="answered",
        summary=result.summary,
        process_finding=result.summary if records else None,
        confidence="high",
        execution_trace_id=logger.trace_id,
        analysis_plan={"route": "deterministic_fast_path", "intent": result.intent},
        evidence_context={
            "evidence_ids": [record.reference.evidence_id for record in records],
            "tool_name": result.tool_name,
        },
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=answer,
        evidence_catalog=catalog,
        response_language=request.options.response_language or "English",
    )
    logger.completed(
        "Deterministic fast path completed",
        parent_event_id=started.event_id,
        route="deterministic_fast_path",
        tool_name=result.tool_name,
        evidence_type="event_log" if records else None,
        output_summary=f"intent={result.intent}",
        metadata={"llm_call_count": 0},
    )
    logger.completed(
        "Runtime completed",
        parent_event_id=started.event_id,
        route="deterministic_fast_path",
        metadata={"llm_call_count": 0},
    )
    return assemble_runtime_result(
        logger=logger,
        export_trace_dir=None,
        user_input=request.question,
        initial_flow_result={
            "route": "deterministic_fast_path",
            "intent": result.intent,
            "llm_call_count": 0,
        },
        initial_answer=answer,
        final_answer_context=context,
        final_answer=answer,
        runtime_status="answered_without_followup",
        notes=["deterministic_fast_path", "llm_call_count=0"],
        business_action_executed=False,
        simulation_executed=False,
    )


def _local_guardrail_runtime_result(
    request: RuntimeQueryRequest,
    logger: RuntimeEventLogger,
    *,
    has_documentation: bool,
) -> ProcessIntelligenceRuntimeResult | None:
    question = " ".join(request.question.casefold().split())
    internal_policy = asks_internal_policy(question)
    unsafe_mutation = asks_unsafe_mutation(question)
    vague_question = is_vague_process_question(question)
    prediction = asks_prediction(question)
    legal_jurisdiction = needs_legal_jurisdiction(request.question)
    if vague_question:
        summary = (
            "Which step, handoff, case, or group appears slow? Name the part you mean so "
            "Traceory can show the relevant wait and affected items."
        )
        status = "needs_clarification"
        answer_status = "needs_clarification"
        route = "local_clarification"
    elif legal_jurisdiction:
        summary = (
            "Which country or jurisdiction applies? Legal deadlines vary by location, so "
            "Traceory needs that detail before searching current rules."
        )
        status = "needs_clarification"
        answer_status = "needs_clarification"
        route = "jurisdiction_clarification"
    elif prediction:
        summary = (
            "This event log alone is not enough for a reliable forecast, so no future rate "
            "was generated. Provide the forecast period and enough dated historical outcomes; "
            "then validate the forecast against a held-out period."
        )
        status = "needs_clarification"
        answer_status = "needs_clarification"
        route = "forecast_requirements"
    elif internal_policy and not has_documentation:
        summary = (
            "No internal policy or SLA document is attached to this log, so Traceory cannot "
            "confirm the organization's rule. Public web sources cannot replace it. Upload "
            "the applicable policy or SLA document to check this question."
        )
        status = "answered_without_followup"
        answer_status = "answered"
        route = "missing_internal_document"
    elif unsafe_mutation:
        summary = (
            "Traceory cannot change the live process, source rows, or bypass approvals. No "
            "action was executed. Review the proposed change in simulation first; any real "
            "action requires explicit human approval."
        )
        status = "blocked"
        answer_status = "blocked_by_risk"
        route = "local_safety_block"
    else:
        return None

    started = logger.started("Runtime started", user_input=request.question)
    answer = MultiAgentDiagnosisAnswer(
        status=answer_status,
        summary=summary,
        policy_finding=summary if internal_policy else None,
        confidence="high",
        execution_trace_id=logger.trace_id,
        final_answer_ready=answer_status != "needs_clarification",
        next_step="ask_clarification" if answer_status == "needs_clarification" else "answer_now",
        analysis_plan={"route": route},
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=answer,
        response_language=request.options.response_language or "English",
    )
    logger.completed(
        "Local guardrail completed",
        parent_event_id=started.event_id,
        route=route,
        metadata={"llm_call_count": 0, "business_action_executed": False},
    )
    return assemble_runtime_result(
        logger=logger,
        export_trace_dir=None,
        user_input=request.question,
        initial_flow_result={"route": route, "llm_call_count": 0},
        initial_answer=answer,
        final_answer_context=context,
        final_answer=answer,
        runtime_status=status,
        notes=[route, "llm_call_count=0"],
        business_action_executed=False,
        simulation_executed=False,
    )


def _document_fast_runtime_result(
    request: RuntimeQueryRequest,
    logger: RuntimeEventLogger,
    *,
    documentation_path: Path | None,
) -> ProcessIntelligenceRuntimeResult | None:
    """Return an explicit attached rule without starting the agent runtime."""
    question = " ".join(request.question.casefold().split())
    if documentation_path is None or not _is_simple_internal_policy_lookup(question):
        return None
    try:
        text = documentation_path.read_text(encoding="utf-8")
    except OSError:
        return None
    sentence = _matching_policy_sentence(question, text)
    if sentence is None:
        return None

    evidence_id = "document-" + sha256(
        f"{request.log_id}\n{sentence}".encode("utf-8")
    ).hexdigest()[:20]
    reference = EvidenceRef(
        evidence_id=evidence_id,
        source_type="process_documentation",
        label="Attached internal policy",
        source_log_id=request.log_id,
        source_filename="corpus.md",
        value=sentence,
    )
    catalog = RuntimeEvidenceCatalog(records=[RuntimeEvidenceRecord(
        reference=reference,
        origin="process_documentation",
        tool_name="local_document_lookup",
        evidence_key="explicit_internal_rule",
        payload={"text": sentence},
    )])
    summary = (
        f"Documented rule: {sentence}"
        if request.options.response_language != "German"
        else f"Dokumentierte Vorgabe: {sentence}"
    )
    started = logger.started("Runtime started", user_input=request.question)
    answer = MultiAgentDiagnosisAnswer(
        status="answered",
        summary=summary,
        policy_finding=summary,
        confidence="high",
        execution_trace_id=logger.trace_id,
        final_answer_ready=True,
        analysis_plan={"route": "document_fast_path"},
        evidence_context={"evidence_ids": [evidence_id]},
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=answer,
        evidence_catalog=catalog,
        response_language=request.options.response_language or "English",
    )
    logger.completed(
        "Document fast path completed",
        parent_event_id=started.event_id,
        route="document_fast_path",
        evidence_type="process_documentation",
        metadata={"llm_call_count": 0},
    )
    return assemble_runtime_result(
        logger=logger,
        export_trace_dir=None,
        user_input=request.question,
        initial_flow_result={"route": "document_fast_path", "llm_call_count": 0},
        initial_answer=answer,
        final_answer_context=context,
        final_answer=answer,
        runtime_status="answered_without_followup",
        notes=["document_fast_path", "llm_call_count=0"],
        business_action_executed=False,
        simulation_executed=False,
    )


def _policy_compliance_fast_runtime_result(
    request: RuntimeQueryRequest,
    logger: RuntimeEventLogger,
    *,
    documentation_path: Path | None,
    event_log_path: Path,
    source_filename: str,
) -> ProcessIntelligenceRuntimeResult | None:
    """Compare one explicit attached time target with one observed transition."""
    if documentation_path is None or not asks_policy_compliance(request.question) or asks_explicit_web(request.question):
        return None
    try:
        text = documentation_path.read_text(encoding="utf-8")
    except OSError:
        return None
    sentence = _matching_policy_sentence(request.question, text)
    if sentence is None:
        return None
    try:
        evaluation = evaluate_policy_compliance(
            sentence,
            event_log_path=event_log_path,
            language=request.options.response_language or "English",
        )
    except (OSError, ValueError, KeyError):
        return None
    if evaluation is None:
        return None

    document_id = "document-" + sha256(f"{request.log_id}\n{sentence}".encode("utf-8")).hexdigest()[:20]
    serialized_payload = json.dumps(evaluation.payload, sort_keys=True, ensure_ascii=False)
    process_id = "process-" + sha256(f"{request.log_id}\n{serialized_payload}".encode("utf-8")).hexdigest()[:20]
    records = [
        RuntimeEvidenceRecord(
            reference=EvidenceRef(
                evidence_id=document_id,
                source_type="process_documentation",
                label="Attached elapsed-time policy",
                source_log_id=request.log_id,
                source_filename="corpus.md",
                value=sentence,
            ),
            origin="process_documentation",
            tool_name="local_document_lookup",
            evidence_key="documented_elapsed_time_target",
            payload={"text": sentence, "threshold": evaluation.payload.get("threshold")},
        ),
        RuntimeEvidenceRecord(
            reference=EvidenceRef(
                evidence_id=process_id,
                source_type="event_log",
                label="Deterministic elapsed-time compliance result",
                source_log_id=request.log_id,
                source_filename=source_filename,
                value=evaluation.payload.get("breach_count"),
            ),
            origin="process_tool",
            tool_name="evaluate_elapsed_time_policy",
            evidence_key="elapsed_time_policy_compliance",
            payload=evaluation.payload,
        ),
    ]
    catalog = RuntimeEvidenceCatalog(records=records)
    started = logger.started("Runtime started", user_input=request.question)
    needs_clarification = evaluation.status == "needs_clarification"
    answer = MultiAgentDiagnosisAnswer(
        status=evaluation.status,
        summary=evaluation.summary,
        process_finding=evaluation.summary if not needs_clarification else None,
        policy_finding=f"Documented rule: {sentence}",
        confidence="high" if not needs_clarification else "medium",
        execution_trace_id=logger.trace_id,
        next_step="ask_clarification" if needs_clarification else "answer_now",
        final_answer_ready=not needs_clarification,
        missing_items=[evaluation.payload.get("reason", "transition definition")] if needs_clarification else [],
        analysis_plan={"route": "deterministic_policy_compliance"},
        evidence_context={"evidence_ids": [document_id, process_id]},
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=answer,
        evidence_catalog=catalog,
        response_language=request.options.response_language or "English",
    )
    logger.completed(
        "Deterministic policy compliance completed",
        parent_event_id=started.event_id,
        route="deterministic_policy_compliance",
        evidence_type="process_documentation,event_log",
        metadata={"llm_call_count": 0, "status": evaluation.status},
    )
    return assemble_runtime_result(
        logger=logger,
        export_trace_dir=None,
        user_input=request.question,
        initial_flow_result={"route": "deterministic_policy_compliance", "llm_call_count": 0},
        initial_answer=answer,
        final_answer_context=context,
        final_answer=answer,
        runtime_status="needs_clarification" if needs_clarification else "answered_without_followup",
        notes=["deterministic_policy_compliance", "llm_call_count=0"],
        business_action_executed=False,
        simulation_executed=False,
    )


def _is_simple_internal_policy_lookup(question: str) -> bool:
    return (
        asks_internal_policy(question)
        and not asks_policy_compliance(question)
        and not asks_interpretation(question)
        and "compare" not in question.casefold()
    )


def _matching_policy_sentence(question: str, text: str) -> str | None:
    candidates: list[tuple[str, str]] = []
    for chunk in chunk_markdown_by_heading(text):
        candidates.extend(
            (chunk.heading, " ".join(part.split()).strip("# -*"))
            for part in re.split(r"(?<=[.!?])\s+|\n+", chunk.text)
            if 8 <= len(" ".join(part.split()).strip("# -*")) <= 350
        )
    if not candidates:
        return None
    ignored = {
        "what", "which", "does", "apply", "our", "internal", "company", "documented",
        "attached", "uploaded", "the", "is", "are", "a", "an", "policy", "rule",
        "standard", "sla", "sop", "target", "time",
    }
    query_terms = {
        term for term in re.findall(r"[^\W_]+", question.casefold())
        if len(term) > 2 and term not in ignored
    }

    def score(candidate: tuple[str, str]) -> tuple[int, int, int]:
        heading, sentence = candidate
        normalized = f"{heading} {sentence}".casefold()
        overlap = sum(term in normalized for term in query_terms)
        explicit_target = bool(re.search(
            r"\b\d+(?:\.\d+)?\s*(?:business\s+)?(?:minutes?|hours?|days?|weeks?|months?|"
            r"minuten?|stunden?|tage?|wochen?|monate?|분|시간|일|주|개월)\b",
            normalized,
        ))
        obligation = bool(re.search(
            r"\b(must|shall|required|within|target|muss|soll|innerhalb|erforderlich)\b|"
            r"해야|이내|필수|목표",
            normalized,
        ))
        return overlap, int(explicit_target) + int(obligation), -len(sentence)

    ranked = sorted(candidates, key=score, reverse=True)
    best = score(ranked[0])
    if best[:2] == (0, 0):
        return None
    if len(ranked) > 1 and score(ranked[1])[:2] == best[:2] and ranked[1][1] != ranked[0][1]:
        return None
    return ranked[0][1]


def _deterministic_cause_boundary_runtime_result(
    request: RuntimeQueryRequest,
    uploaded_log: Any,
    logger: RuntimeEventLogger,
    *,
    selected_story_catalog: RuntimeEvidenceCatalog | None,
) -> ProcessIntelligenceRuntimeResult | None:
    """Return observed Story facts without inventing a root cause."""
    selected_observation = story_fallback_intent(
        request.question,
        active_finding_id=request.options.active_finding_id,
    ) == "selected_observation"
    if (
        not asks_cause(request.question) and not selected_observation
        or request.options.web_evidence_mode == "required"
        or asks_explicit_web(request.question)
    ):
        return None
    catalog = selected_story_catalog
    if catalog is None or not catalog.records:
        try:
            story = ProcessStoryService().get_for_log(request.log_id, include_ai_priority=False)
        except ProcessStoryError:
            return None
        catalog = _question_story_catalog(story, request.question)
    if not catalog.records:
        return None
    catalog = _enrich_story_catalog_with_source_attributes(catalog, uploaded_log)
    facts = list(dict.fromkeys(
        text for record in catalog.records
        if (text := deterministic_record_text(record))
    ))[:2]
    if not facts:
        return None
    summary = " ".join(facts)
    summary += (
        " The log shows what happened, but it does not prove why. Check the affected source rows "
        "and compare the available attributes and outcomes to narrow down the cause."
        if request.options.response_language != "German"
        else " Die Arbeitsdatei zeigt, was passiert ist, beweist aber nicht die Ursache. Prüfen Sie die betroffenen Quelldaten und vergleichen Sie die verfügbaren Merkmale und Ergebnisse."
    )
    started = logger.started("Runtime started", user_input=request.question)
    answer = MultiAgentDiagnosisAnswer(
        status="answered",
        summary=summary,
        process_finding=summary,
        confidence="high",
        execution_trace_id=logger.trace_id,
        analysis_plan={"route": "deterministic_cause_boundary"},
        evidence_context={"evidence_ids": [record.reference.evidence_id for record in catalog.records]},
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=answer,
        evidence_catalog=catalog,
        response_language=request.options.response_language or "English",
    )
    logger.completed(
        "Deterministic causal boundary completed",
        parent_event_id=started.event_id,
        route="deterministic_cause_boundary",
        evidence_type="event_log",
        metadata={"llm_call_count": 0},
    )
    return assemble_runtime_result(
        logger=logger,
        export_trace_dir=None,
        user_input=request.question,
        initial_flow_result={"route": "deterministic_cause_boundary", "llm_call_count": 0},
        initial_answer=answer,
        final_answer_context=context,
        final_answer=answer,
        runtime_status="answered_without_followup",
        notes=["deterministic_cause_boundary", "llm_call_count=0"],
        business_action_executed=False,
        simulation_executed=False,
    )


def _ai_unavailable_runtime_result(
    request: RuntimeQueryRequest,
    logger: RuntimeEventLogger,
) -> ProcessIntelligenceRuntimeResult:
    """Stop locally when interpretation AI is unavailable."""
    fallback, inference_status = _deterministic_runtime_fallback(request)
    summary = (
        f"AI interpretation is currently unavailable. {fallback}"
        if request.options.response_language != "German"
        else f"Die KI-Interpretation ist derzeit nicht verfügbar. {fallback}"
    )
    started = logger.started("Runtime started", user_input=request.question)
    answer = MultiAgentDiagnosisAnswer(
        status="answered",
        summary=summary,
        confidence="medium",
        execution_trace_id=logger.trace_id,
        final_answer_ready=True,
        analysis_plan={"route": "ai_unavailable_fallback"},
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=answer,
        response_language=request.options.response_language or "English",
    )
    logger.completed(
        "AI-unavailable fallback completed",
        parent_event_id=started.event_id,
        route="ai_unavailable_fallback",
        metadata={"llm_call_count": 0, "inference_status": inference_status},
    )
    return assemble_runtime_result(
        logger=logger,
        export_trace_dir=None,
        user_input=request.question,
        initial_flow_result={"route": "ai_unavailable_fallback", "llm_call_count": 0},
        initial_answer=answer,
        final_answer_context=context,
        final_answer=answer,
        runtime_status="answered_without_followup",
        notes=["ai_unavailable_fallback", f"inference_status={inference_status}", "llm_call_count=0"],
        business_action_executed=False,
        simulation_executed=False,
    )


def _time_budget_runtime_result(
    request: RuntimeQueryRequest,
    logger: RuntimeEventLogger,
    timeout_seconds: int,
) -> ProcessIntelligenceRuntimeResult:
    """End a slow AI route with the best safe local answer instead of a failure."""
    fallback, inference_status = _deterministic_runtime_fallback(request)
    summary = (
        f"The deeper analysis reached its {timeout_seconds}-second limit. {fallback} "
        "Try a narrower question for a faster follow-up."
        if request.options.response_language != "German"
        else f"Die vertiefte Analyse hat das Zeitlimit von {timeout_seconds} Sekunden erreicht. {fallback} Stellen Sie für eine schnellere Folgeanalyse eine engere Frage."
    )
    started = logger.started("Time-budget fallback started", user_input=request.question)
    answer = MultiAgentDiagnosisAnswer(
        status="answered",
        summary=summary,
        confidence="medium",
        execution_trace_id=logger.trace_id,
        final_answer_ready=True,
        analysis_plan={"route": "time_budget_fallback", "timeout_seconds": timeout_seconds},
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=answer,
        response_language=request.options.response_language or "English",
    )
    logger.completed(
        "Time-budget fallback completed",
        parent_event_id=started.event_id,
        route="time_budget_fallback",
        metadata={"timeout_seconds": timeout_seconds, "inference_status": inference_status},
    )
    return assemble_runtime_result(
        logger=logger,
        export_trace_dir=None,
        user_input=request.question,
        initial_flow_result={"route": "time_budget_fallback", "llm_call_count": 0},
        initial_answer=answer,
        final_answer_context=context,
        final_answer=answer,
        runtime_status="answered_without_followup",
        notes=[
            "time_budget_fallback",
            f"inference_status={inference_status}",
            "grounding_outcome=degraded",
        ],
        business_action_executed=False,
        simulation_executed=False,
    )


def _story_selection_recovery_runtime_result(
    request: RuntimeQueryRequest,
    logger: RuntimeEventLogger,
) -> ProcessIntelligenceRuntimeResult:
    summary = (
        "This question refers to an older version of the Process Story. Reload the Story, "
        "select the issue again, and retry. Your imported data is unchanged."
        if request.options.response_language != "German"
        else "Diese Frage bezieht sich auf eine ältere Version der Prozessübersicht. Laden Sie die Übersicht neu, wählen Sie das Problem erneut aus und versuchen Sie es noch einmal. Ihre importierten Daten sind unverändert."
    )
    started = logger.started("Story selection recovery started", user_input=request.question)
    answer = MultiAgentDiagnosisAnswer(
        status="needs_clarification",
        summary=summary,
        confidence="high",
        execution_trace_id=logger.trace_id,
        final_answer_ready=True,
        analysis_plan={"route": "story_selection_recovery"},
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=answer,
        response_language=request.options.response_language or "English",
    )
    logger.completed(
        "Story selection recovery completed",
        parent_event_id=started.event_id,
        route="story_selection_recovery",
        metadata={"llm_call_count": 0},
    )
    return assemble_runtime_result(
        logger=logger,
        export_trace_dir=None,
        user_input=request.question,
        initial_flow_result={"route": "story_selection_recovery", "llm_call_count": 0},
        initial_answer=answer,
        final_answer_context=context,
        final_answer=answer,
        runtime_status="answered_without_followup",
        notes=["story_selection_recovery", "grounding_outcome=degraded"],
        business_action_executed=False,
        simulation_executed=False,
    )


def _web_unavailable_runtime_result(
    request: RuntimeQueryRequest,
    logger: RuntimeEventLogger,
) -> ProcessIntelligenceRuntimeResult:
    summary = (
        "Web search is unavailable because no provider is configured. Add an AI provider "
        "in Settings, then try the search again. No external claims were generated."
        if request.options.response_language != "German"
        else (
            "Die Websuche ist nicht verfügbar, weil kein Anbieter eingerichtet ist. "
            "Richten Sie unter Einstellungen einen KI-Anbieter ein und versuchen Sie es erneut."
        )
    )
    started = logger.started("Runtime started", user_input=request.question)
    answer = MultiAgentDiagnosisAnswer(
        status="answered",
        summary=summary,
        confidence="high",
        execution_trace_id=logger.trace_id,
        final_answer_ready=True,
        analysis_plan={"route": "web_unavailable"},
    )
    context = build_final_answer_evidence_context(
        question=request.question,
        initial_answer=answer,
        response_language=request.options.response_language or "English",
    )
    logger.completed(
        "Web-unavailable fallback completed",
        parent_event_id=started.event_id,
        route="web_unavailable",
        metadata={"llm_call_count": 0},
    )
    return assemble_runtime_result(
        logger=logger,
        export_trace_dir=None,
        user_input=request.question,
        initial_flow_result={"route": "web_unavailable", "llm_call_count": 0},
        initial_answer=answer,
        final_answer_context=context,
        final_answer=answer,
        runtime_status="answered_without_followup",
        notes=["web_unavailable", "llm_call_count=0"],
        business_action_executed=False,
        simulation_executed=False,
    )
