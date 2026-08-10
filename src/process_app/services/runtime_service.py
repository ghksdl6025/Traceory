import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Awaitable, Literal

from process_app.config import settings
from process_app.schemas.api_runtime import (
    RuntimeQueryOptions,
    RuntimeQueryRequest,
    RuntimeQueryResponse,
)
from process_app.schemas.api_runs import RunFailureCode, RunResultResponse
from process_app.services.conversation_service import ConversationService
from process_app.services.app_settings_service import AppSettingsService
from process_app.services.log_service import LogService
from process_app.services.log_profile_service import LogProfileService
from process_app.services.document_service import DocumentService
from process_app.services.process_story_service import ProcessStoryError, ProcessStoryService
from process_app.services.runtime_story_evidence import (
    build_selected_story_evidence_catalog,
)
from process_app.services.run_service import RunService
from process_app.services.approval_service import ApprovalService
from process_app.services.artifact_service import ArtifactService

# The API layer intentionally keeps the core runtime import in this file only.
from orchestration.process_intelligence_runtime import (
    ProcessIntelligenceRuntimeResult,
    run_process_intelligence_runtime,
)
from orchestration.runtime_event_log import RuntimeEventLogger
from pi_schemas.runtime_evidence import RuntimeEvidenceCatalog
from pi_schemas.grounded_claims import grounding_outcome_from_notes


@dataclass(frozen=True)
class ResolvedStoryRuntimeContext:
    prompt_context: dict[str, Any]
    evidence_catalog: RuntimeEvidenceCatalog

    def __getitem__(self, key: str) -> Any:
        return self.prompt_context[key]


class RuntimeService:
    def __init__(
        self,
        run_service: RunService | None = None,
        log_service: LogService | None = None,
        conversation_service: ConversationService | None = None,
        approval_service: ApprovalService | None = None,
        artifact_service: ArtifactService | None = None,
    ) -> None:
        self.artifact_service = (
            artifact_service
            or getattr(run_service, "artifact_service", None)
            or ArtifactService()
        )
        self.run_service = run_service or RunService(artifact_service=self.artifact_service)
        self.run_service.artifact_service = self.artifact_service
        self.log_service = log_service or LogService()
        self.conversation_service = conversation_service or ConversationService()
        self.approval_service = approval_service or ApprovalService(run_service=self.run_service)

    async def submit_runtime_query(
        self,
        request: RuntimeQueryRequest,
        background_scheduler: Callable[[Callable[..., Awaitable[None]], str, RuntimeQueryRequest], None] | None = None,
    ) -> RuntimeQueryResponse:
        uploaded_log = self.log_service.get_log(request.log_id)
        if uploaded_log is None:
            raise ValueError("Log not found")

        conversation_id = request.conversation_id or self.conversation_service.create_conversation()
        self.conversation_service.append(conversation_id, role="user", text=request.question)
        request = request.model_copy(update={"conversation_id": conversation_id})
        run = self.run_service.create_run(
            log_id=request.log_id,
            question=request.question,
            options=request.options.model_dump(mode="json", exclude_none=True),
        )
        run_id = run.run_id

        if request.execution_mode == "background":
            if background_scheduler is None:
                raise ValueError("Background scheduler is required for background execution.")
            background_scheduler(self.execute_runtime_run, run_id, request)
            return _response(
                self.run_service.get_run_result(run_id),
                polling_url=f"/api/runs/{run_id}",
                conversation_id=conversation_id,
            )

        await self.execute_runtime_run(run_id, request)
        return _response(self.run_service.get_run_result(run_id), conversation_id=conversation_id)

    async def execute_runtime_run(
        self,
        run_id: str,
        request: RuntimeQueryRequest,
    ) -> None:
        uploaded_log = self.log_service.get_log(request.log_id)
        if uploaded_log is None:
            self.run_service.fail_run(run_id, "Log not found", error_type="ValueError")
            return

        self.run_service.mark_run_running(run_id)
        try:
            app_settings = AppSettingsService()
            options = request.options
            web_mode = options.web_evidence_mode
            web_enabled = web_mode != "disabled"
            force_web_followup = web_mode == "required"
            resolved_story = _resolve_story_selection(options, request.log_id)
            if isinstance(resolved_story, ResolvedStoryRuntimeContext):
                story_selection = resolved_story.prompt_context
                story_evidence_catalog = resolved_story.evidence_catalog
            else:  # Compatibility for injected resolvers.
                story_selection = resolved_story
                story_evidence_catalog = None
            agent_prompt_context = _question_with_context(
                question=request.question,
                conversation_id=request.conversation_id,
                uploaded_log=uploaded_log,
                filter_context=request.filter_context,
                response_language=options.response_language,
                story_selection=story_selection,
            )
            analysis_context = _analysis_context(
                conversation_id=request.conversation_id,
                uploaded_log=uploaded_log,
                filter_context=request.filter_context,
                story_selection=story_selection,
            )
            agent_model = _build_agent_model(app_settings)

            event_log_path = Path(uploaded_log.stored_path).resolve()
            active_filter = request.filter_context.model_dump(exclude_none=True)
            if active_filter and active_filter != {"preset": "all"}:
                filtered = LogProfileService(self.log_service).filtered_events(
                    request.log_id,
                    request.filter_context,
                )
                if filtered is None or filtered[0].empty:
                    raise ValueError("The selected filter contains no cases.")
                events, mapping = filtered
                analysis_input = events.drop(columns=["_ts"], errors="ignore").copy()
                analysis_input["case_id"] = events[mapping.case_id_column].astype(str)
                analysis_input["activity"] = events[mapping.activity_column].astype(str)
                analysis_input["timestamp"] = events["_ts"]
                event_log_path = (settings.runs_dir / run_id / "analysis_input.csv").resolve()
                analysis_input.to_csv(event_log_path, index=False)

            documentation_path = DocumentService().corpus_path(request.log_id)
            runtime_logger = RuntimeEventLogger(
                event_sink=lambda event: self.run_service.append_run_event(
                    run_id,
                    event.model_dump(mode="json"),
                )
            )
            result = await run_process_intelligence_runtime(
                user_input=agent_prompt_context,
                raw_user_question=request.question,
                proposal_store_path=settings.proposal_store_path,
                export_trace_dir=self.artifact_service.artifact_root(run_id),
                event_log_path=event_log_path,
                documentation_path=documentation_path.resolve() if documentation_path else None,
                analysis_context=analysis_context,
                process_story_evidence_catalog=story_evidence_catalog,
                web_evidence_provider=_build_web_evidence_provider(web_enabled),
                force_web_followup=force_web_followup,
                response_language=options.response_language or "English",
                model=agent_model,
                runtime_logger=runtime_logger,
            )
            result = self._attach_pending_approval(result, request)
            payload = result.model_dump(mode="json")
            payload = _user_safe_runtime_payload(payload, request)
            self.run_service.complete_run(run_id, payload)
            answer = (payload.get("final_answer") or {}).get("summary")
            if request.conversation_id and answer:
                self.conversation_service.append(
                    request.conversation_id,
                    role="assistant",
                    text=answer,
                    run_id=run_id,
                    status=payload.get("runtime_status"),
                )
        except Exception as exc:
            failure_code = _classify_runtime_failure(type(exc).__name__, str(exc))
            user_message, inference_status = _runtime_failure_presentation(
                request,
                failure_code,
            )
            self.run_service.fail_run(
                run_id,
                str(exc),
                error_type=type(exc).__name__,
                user_message=user_message,
                inference_status=inference_status,
                failure_code=failure_code,
            )
            if request.conversation_id:
                self.conversation_service.append(
                    request.conversation_id,
                    role="assistant",
                    text=user_message,
                    run_id=run_id,
                    status="failed",
                )

    def _attach_pending_approval(
        self,
        result: ProcessIntelligenceRuntimeResult,
        request: RuntimeQueryRequest,
    ) -> ProcessIntelligenceRuntimeResult:
        if not getattr(result, "approval_required", False) or getattr(result, "approval_request", None) is not None:
            return result
        approval = self.approval_service.create_request(
            answer=result.final_answer,
            raw_user_question=request.question,
        )
        context = result.final_answer_context
        if context is not None:
            context = context.model_copy(update={"approval_request": approval})
        return result.model_copy(
            update={
                "approval_request": approval,
                "approval_decision": "skip",
                "final_answer_context": context,
            }
        )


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

    failure_code = _classify_runtime_failure_payload(payload)
    user_message, inference_status = _runtime_failure_presentation(request, failure_code)
    payload["final_answer"] = {
        **(payload.get("final_answer") or {}),
        "summary": user_message,
    }
    payload["inference_status"] = inference_status
    payload["failure_code"] = failure_code
    payload["user_message"] = user_message
    return payload


def _runtime_failure_presentation(
    request: RuntimeQueryRequest,
    failure_code: RunFailureCode,
) -> tuple[str, str | None]:
    fallback_message, fallback_status = _deterministic_runtime_fallback(request)
    if fallback_status == "deterministic_fallback":
        return fallback_message, fallback_status

    messages = {
        "agent_output_validation_failed": (
            "Traceory found process evidence, but could not process the AI response. "
            "The verified Process Story is still available.",
            "Traceory hat Prozessnachweise gefunden, konnte die KI-Antwort aber nicht verarbeiten. "
            "Die überprüfte Process Story bleibt verfügbar.",
        ),
        "provider_failed": (
            "The AI service did not respond. The verified Process Story is still available.",
            "Der KI-Dienst hat nicht geantwortet. Die überprüfte Process Story bleibt verfügbar.",
        ),
        "runtime_failed": (
            "The analysis stopped because of a processing error. "
            "The verified Process Story is still available.",
            "Die Analyse wurde wegen eines Verarbeitungsfehlers beendet. "
            "Die überprüfte Process Story bleibt verfügbar.",
        ),
    }
    english, german = messages[failure_code]
    return _runtime_fallback_text(request, english=english, german=german), None


def _classify_runtime_failure_payload(payload: dict[str, Any]) -> RunFailureCode:
    final_answer = payload.get("final_answer") or {}
    details = " ".join(
        [
            *(str(note) for note in payload.get("notes") or []),
            str(final_answer.get("summary") or ""),
        ]
        + [
            str(event.get("error"))
            for event in payload.get("runtime_events") or []
            if isinstance(event, dict) and event.get("error")
        ]
    )
    return _classify_runtime_failure("", details)


def _classify_runtime_failure(error_type: str, details: str) -> RunFailureCode:
    normalized = f"{error_type} {details}".casefold()
    if any(
        marker in normalized
        for marker in (
            "invalid json when parsing",
            "pydantic validation",
            "validation error",
        )
    ):
        return "agent_output_validation_failed"
    if any(
        marker in normalized
        for marker in (
            "apiconnectionerror",
            "apitimeouterror",
            "authenticationerror",
            "ratelimiterror",
        )
    ):
        return "provider_failed"
    return "runtime_failed"


def _deterministic_runtime_fallback(
    request: RuntimeQueryRequest,
) -> tuple[str, str]:
    intent = _fallback_intent(
        request.question,
        active_finding_id=request.options.active_finding_id,
    )
    if intent == "unsupported":
        return _insufficient_evidence_fallback(request)

    try:
        journey_id = request.options.journey_id
        story = (
            ProcessStoryService().get(journey_id)
            if isinstance(journey_id, str) and journey_id and not journey_id.startswith("log:")
            else ProcessStoryService().get_for_log(request.log_id)
        )
        if intent == "priority":
            priority_id = getattr(story, "priority_finding_id", None)
            finding = next(
                (item for item in story.findings if item.finding_id == priority_id),
                None,
            )
            finding = finding or max(
                story.findings,
                key=lambda item: item.rank_score,
                default=None,
            )
            if finding is None:
                return _insufficient_evidence_fallback(request)
            return (
                _runtime_fallback_text(
                    request,
                    english=(
                        "Traceory could not generate an interpretation. "
                        "The verified Process Story currently ranks this issue highest: "
                        f"{finding.observed_fact}"
                    ),
                    german=(
                        "Traceory konnte keine Interpretation erstellen. "
                        "Die überprüfte Process Story stuft derzeit dieses Problem am höchsten ein: "
                        f"{finding.observed_fact}"
                    ),
                ),
                "deterministic_fallback",
            )

        if intent == "selected_observation":
            finding = next(
                (
                    item
                    for item in story.findings
                    if item.finding_id == request.options.active_finding_id
                ),
                None,
            )
            if finding is None:
                return _insufficient_evidence_fallback(request)
            return (
                _runtime_fallback_text(
                    request,
                    english=(
                        "Traceory could not generate an interpretation. "
                        "The selected issue still has this verified observation: "
                        f"{finding.observed_fact}"
                    ),
                    german=(
                        "Traceory konnte keine Interpretation erstellen. "
                        "Für das ausgewählte Problem liegt weiterhin diese überprüfte Beobachtung vor: "
                        f"{finding.observed_fact}"
                    ),
                ),
                "deterministic_fallback",
            )

        outcomes = story.terminal_outcome_summary
        if outcomes is not None and outcomes.values:
            item = story.perspective.case_label.strip().lower() or "item"
            items = item if item.endswith("s") else f"{item}s"
            german = request.options.response_language == "German"
            observed = "; ".join(
                (
                    f"{outcome.count} {item if outcome.count == 1 else items} "
                    f"{'endete' if outcome.count == 1 else 'endeten'} als {outcome.value}"
                    if german
                    else f"{outcome.count} {item if outcome.count == 1 else items} ended as {outcome.value}"
                )
                for outcome in outcomes.values
            )
            return (
                _runtime_fallback_text(
                    request,
                    english=(
                        "Traceory could not generate an interpretation. "
                        "For this outcome question, the verified Process Story shows: "
                        f"{observed}."
                    ),
                    german=(
                        "Traceory konnte keine Interpretation erstellen. "
                        "Für diese Ergebnisfrage zeigt die überprüfte Process Story: "
                        f"{observed}."
                    ),
                ),
                "deterministic_fallback",
            )
    except Exception:
        pass
    return _insufficient_evidence_fallback(request)


def _fallback_intent(
    question: str,
    *,
    active_finding_id: str | None,
) -> Literal["priority", "terminal_outcome", "selected_observation", "unsupported"]:
    normalized = re.sub(r"[?!.]+$", "", question.strip().casefold())
    priority_questions = {
        "what business problem matters most",
        "which problem matters most",
        "which problem is most important",
        "what is the highest-priority issue",
        "what is the top problem",
        "which issue should be prioritized",
        "what is the biggest problem",
        "welches problem ist am wichtigsten",
        "was hat die höchste priorität",
        "was ist das wichtigste problem",
        "welches problem sollte priorisiert werden",
        "was ist das grösste problem",
    }
    terminal_outcome_questions = {
        "what were the final outcomes",
        "show the terminal outcome distribution",
        "how did the cases end",
        "what is the final status breakdown",
        "was waren die endergebnisse",
        "wie endeten die vorgänge",
        "wie sieht die endstatusverteilung aus",
    }
    selected_observation_questions = {
        "what should i check first",
        "what happened in this issue",
        "what does this finding show",
        "summarize this issue",
        "what is the verified observation",
        "what do we know about this problem",
        "was ist bei diesem problem passiert",
        "was zeigt dieser hinweis",
        "fasse dieses problem zusammen",
        "was ist die überprüfte beobachtung",
    }
    if normalized in priority_questions:
        return "priority"
    if normalized in terminal_outcome_questions or re.fullmatch(
        r"(?:how many .+ (?:were|was) .+|how many .+ ended as .+|wie viele .+ wurden .+)",
        normalized,
    ):
        return "terminal_outcome"
    if active_finding_id and normalized in selected_observation_questions:
        return "selected_observation"
    return "unsupported"


def _runtime_fallback_text(
    request: RuntimeQueryRequest,
    *,
    english: str,
    german: str,
) -> str:
    return german if request.options.response_language == "German" else english


def _insufficient_evidence_fallback(
    request: RuntimeQueryRequest,
) -> tuple[str, Literal["insufficient_evidence"]]:
    return (
        _runtime_fallback_text(
            request,
            english=(
                "Traceory could not answer this question from verified evidence. "
                "The Process Story is still available, but its current facts do not directly "
                "answer the question."
            ),
            german=(
                "Traceory konnte diese Frage nicht mit überprüften Nachweisen beantworten. "
                "Die Process Story ist weiterhin verfügbar, aber ihre aktuellen Fakten "
                "beantworten diese Frage nicht direkt."
            ),
        ),
        "insufficient_evidence",
    )


def _build_web_evidence_provider(enabled: bool) -> Any | None:
    app_settings = AppSettingsService()
    if not enabled or not app_settings.get_openai_api_key():
        return None

    from web_evidence.openai_provider import OpenAIWebEvidenceProvider
    from web_evidence.cached_provider import CachedWebEvidenceProvider

    return CachedWebEvidenceProvider(
        OpenAIWebEvidenceProvider(model=settings.openai_web_model),
        settings.web_evidence_cache_dir,
        settings.web_evidence_cache_ttl_seconds,
    )


def _build_agent_model(app_settings: AppSettingsService) -> Any:
    app_settings.get_openai_api_key()
    return app_settings.get_openai_model()


def _question_with_context(
    question: str,
    conversation_id: str | None,
    uploaded_log: Any,
    filter_context: Any | None = None,
    response_language: str | None = None,
    story_selection: dict[str, Any] | None = None,
) -> str:
    recent_messages = ConversationService().recent(conversation_id, limit=8) if conversation_id else []
    recent_turns = [
        f"- {message.role}: {message.text}"
        for message in recent_messages
    ]
    columns = ", ".join((uploaded_log.columns or [])[:12])
    context = [
        "Use the uploaded event log for all phrases like 'this log', 'our event log', or 'it'.",
        f"Uploaded log: {uploaded_log.original_filename}",
        f"Rows: {uploaded_log.row_count}",
        f"Columns: {columns}",
    ]
    if uploaded_log.process_context and uploaded_log.process_context.summary:
        context.append(f"User-confirmed process context: {uploaded_log.process_context.summary}")
        if uploaded_log.process_context.suggested_kpis:
            context.append("Domain KPI hints: " + ", ".join(uploaded_log.process_context.suggested_kpis))
    if uploaded_log.transformation_warnings:
        context.append(
            "Source transformation warnings: "
            + "; ".join(warning.message for warning in uploaded_log.transformation_warnings)
        )
    if recent_turns:
        context.append("Recent conversation:\n" + "\n".join(recent_turns))
    active_filter = filter_context.model_dump(exclude_none=True) if filter_context else {}
    if active_filter and active_filter != {"preset": "all"}:
        context.append(f"Active case filter: {active_filter}")
    if story_selection:
        context.append(
            "Selected Process Story context (resolved by the server): "
            + json.dumps(story_selection, ensure_ascii=False)
        )
    if response_language in {"English", "German"}:
        context.append(f"Respond in {response_language}.")
    context.append(f"Current question: {question}")
    return "\n".join(context)


def _analysis_context(
    conversation_id: str | None,
    uploaded_log: Any,
    filter_context: Any | None,
    story_selection: dict[str, Any] | None = None,
) -> dict[str, Any]:
    messages = ConversationService().recent(conversation_id, limit=8) if conversation_id else []
    process_context = uploaded_log.process_context
    context = {
        "dataset": {
            "log_id": uploaded_log.log_id,
            "filename": uploaded_log.original_filename,
            "row_count": uploaded_log.row_count,
            "columns": uploaded_log.columns or [],
            "process_context": process_context.summary if process_context else None,
        },
        "filter": filter_context.model_dump(exclude_none=True) if filter_context else {},
        "conversation": [message.model_dump(mode="json") for message in messages],
        "prior_findings": [message.text for message in messages if message.role == "assistant"],
    }
    if story_selection:
        context["process_story_selection"] = story_selection
    return context


def _resolve_story_selection(
    options: RuntimeQueryOptions,
    log_id: str,
) -> ResolvedStoryRuntimeContext | dict[str, Any]:
    """Resolve contextual Ask IDs against the Journey-owned Process Story."""
    journey_id = options.journey_id
    selection_ids = {
        key: value
        for key, value in (
            ("active_stage_id", options.active_stage_id),
            ("active_finding_id", options.active_finding_id),
            ("active_case_id", options.active_case_id),
        )
        if value is not None
    }
    if journey_id is None and not selection_ids:
        return {}
    if not isinstance(journey_id, str) or not journey_id:
        raise ValueError("A journey_id is required for Process Story context.")
    if any(not isinstance(value, str) or not value for value in selection_ids.values()):
        raise ValueError("Process Story selection IDs must be non-empty strings.")

    try:
        if journey_id.startswith("log:"):
            if journey_id != f"log:{log_id}":
                raise ValueError("The selected Process Story belongs to a different event log.")
            story = ProcessStoryService().get_for_log(log_id)
        else:
            story = ProcessStoryService().get(journey_id)
    except ProcessStoryError as exc:
        raise ValueError(str(exc)) from exc
    if story.generated_log_id != log_id:
        raise ValueError("The selected Journey belongs to a different generated event log.")

    selection: dict[str, Any] = {
        "journey": {
            "journey_id": story.journey_id,
            "title": story.title,
            "summary": story.summary,
        },
        "investigation": {
            "business_context": _story_value(getattr(story, "business_context", None)),
            "lead_inference": _story_value(getattr(story, "inference", None)),
            "priority_finding_id": getattr(story, "priority_finding_id", None),
            # ponytail: cap prompt context; add retrieval only if real Stories exceed this usefully.
            "observations": [
                {
                    "finding_id": finding.finding_id,
                    "finding_type": finding.finding_type,
                    "title": finding.title,
                    "observed_fact": finding.observed_fact,
                    "affected_case_count": finding.affected_case_count,
                    "evidence_refs": [
                        reference.evidence_id
                        for reference in getattr(finding, "evidence_refs", [])
                    ],
                    "segment_concentration": _story_value(
                        getattr(finding, "segment_concentration", None)
                    ),
                    "limitations": list(getattr(finding, "limitations", [])),
                }
                for finding in story.findings[:8]
            ],
        },
    }
    if stage_id := selection_ids.get("active_stage_id"):
        stage = next((item for item in story.stages if item.stage_id == stage_id), None)
        if stage is None:
            raise ValueError("The selected stage is not part of this Process Story.")
        selection["stage"] = {
            "stage_id": stage.stage_id,
            "label": stage.label,
            "activity_names": stage.activity_names,
        }
    if finding_id := selection_ids.get("active_finding_id"):
        finding = next((item for item in story.findings if item.finding_id == finding_id), None)
        if finding is None:
            raise ValueError("The selected finding is not part of this Process Story.")
        selection["finding"] = {
            "finding_id": finding.finding_id,
            "finding_type": finding.finding_type,
            "title": finding.title,
            "observed_fact": finding.observed_fact,
            "stage_ids": finding.stage_ids,
            "affected_case_count": finding.affected_case_count,
        }
    if case_id := selection_ids.get("active_case_id"):
        case = LogProfileService().case_detail(log_id, case_id)
        if case is None:
            raise ValueError("The selected case is not part of this generated event log.")
        selection["case"] = {
            "case_id": case.case_id,
            "event_count": case.event_count,
            "start_timestamp": case.start_timestamp,
            "end_timestamp": case.end_timestamp,
            "duration_seconds": case.duration_seconds,
            "variant": case.variant,
        }
    return ResolvedStoryRuntimeContext(
        prompt_context=selection,
        evidence_catalog=build_selected_story_evidence_catalog(
            story=story,
            active_stage_id=options.active_stage_id,
            active_finding_id=options.active_finding_id,
            active_case_id=options.active_case_id,
        ),
    )


def _story_value(value: Any) -> Any:
    if value is None or isinstance(value, (dict, list, str, int, float, bool)):
        return value
    return value.model_dump(mode="json")


def _response(
    result: RunResultResponse,
    runtime_status: str | None = None,
    polling_url: str | None = None,
    conversation_id: str | None = None,
) -> RuntimeQueryResponse:
    payload = result.model_dump(mode="json")
    return RuntimeQueryResponse(
        run_id=result.run_id,
        log_id=result.log_id,
        question=result.question,
        status=result.lifecycle_status,
        lifecycle_status=result.lifecycle_status,
        answer=result.answer,
        runtime_status=runtime_status or result.runtime_status,
        inference_status=result.inference_status,
        failure_code=result.failure_code,
        user_message=result.user_message,
        created_at=result.created_at,
        started_at=result.started_at,
        completed_at=result.completed_at,
        duration_ms=result.duration_ms,
        requires_approval=result.requires_approval,
        has_tool_proposal=result.has_tool_proposal,
        approval_id=result.approval_id,
        tool_proposal_id=result.tool_proposal_id,
        artifacts=[artifact.model_dump(mode="json") for artifact in result.artifacts],
        error=result.error.model_dump(mode="json") if result.error else None,
        polling_url=polling_url,
        run_url=polling_url,
        conversation_id=conversation_id,
        raw={
            "run": payload,
        },
    )
