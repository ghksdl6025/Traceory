import json
from dataclasses import dataclass
from typing import Any, Callable

from process_app.config import settings
from process_app.schemas.api_runtime import (
    RuntimeQueryOptions,
    RuntimeQueryRequest,
    RuntimeQueryResponse,
)
from process_app.schemas.api_runs import RunResultResponse
from process_app.services.app_settings_service import AppSettingsService
from process_app.services.conversation_service import ConversationService
from process_app.services.log_profile_service import LogProfileService
from process_app.services.process_story_service import ProcessStoryError, ProcessStoryService
from process_app.services.question_intent import is_vague_process_question
from process_app.services.runtime_story_evidence import build_selected_story_evidence_catalog
from pi_schemas.runtime_evidence import RuntimeEvidenceCatalog

def _continue_vague_process_question(
    request: RuntimeQueryRequest,
    conversations: ConversationService,
) -> RuntimeQueryRequest:
    """Attach a short clarification reply to the vague question it answers."""
    if not request.conversation_id:
        return request
    messages = conversations.recent(request.conversation_id, limit=6)
    if len(messages) < 3 or messages[-1].role != "user":
        return request
    clarification = messages[-2]
    if clarification.role != "assistant" or clarification.status != "needs_clarification":
        return request
    previous = next(
        (message for message in reversed(messages[:-2]) if message.role == "user"),
        None,
    )
    if previous is None or not is_vague_process_question(previous.text):
        return request
    target = request.question.strip()
    if not target or len(target) > 200:
        return request
    return request.model_copy(update={
        "question": f"{previous.text.rstrip()} Target: {target}",
    })


class StorySelectionChanged(ValueError):
    """The UI selection no longer belongs to the current Story projection."""


@dataclass(frozen=True)
class ResolvedStoryRuntimeContext:
    prompt_context: dict[str, Any]
    evidence_catalog: RuntimeEvidenceCatalog

    def __getitem__(self, key: str) -> Any:
        return self.prompt_context[key]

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
        context_source = uploaded_log.process_context.source
        context_label = {
            "user": "User-confirmed process context",
            "ai": "AI-inferred process context",
            "unknown": "Activity-label context",
        }.get(context_source, "Process context")
        context.append(f"{context_label}: {uploaded_log.process_context.summary}")
        if uploaded_log.process_context.suggested_kpis:
            context.append("Domain KPI hints: " + ", ".join(uploaded_log.process_context.suggested_kpis))
    if uploaded_log.transformation_warnings:
        context.append(
            "Source transformation warnings: "
            + "; ".join(warning.message for warning in uploaded_log.transformation_warnings)
        )
    if recent_turns:
        context.append("Recent conversation:\n" + "\n".join(recent_turns))
    active_filter = (
        filter_context.model_dump(exclude_defaults=True, exclude_none=True)
        if filter_context
        else {}
    )
    if active_filter and active_filter != {"preset": "all"}:
        context.append(f"Active case filter: {active_filter}")
    if story_selection:
        context.append(
            "Selected Process Story context (resolved by the server): "
            + json.dumps(story_selection, ensure_ascii=False)
        )
    if response_language in {"English", "German"}:
        context.append(f"Respond in {response_language}.")
    if response_language == "German":
        context.append(
            "Write for a non-technical operations owner in plain German. Say Vorgang/Vorgänge instead of case/Fall, "
            "Arbeitsdatei instead of Upload-Log or event log, describe a wait as 'zwischen Schritt X und Schritt Y' "
            "instead of Transition, say größte Verzögerung instead of Bottleneck, and say Webquellen instead of "
            "Web Evidence. Use Zeile instead of row. Keep filenames, original column names, and recorded activity "
            "values unchanged, and clearly present them as source values."
        )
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
        "filter": (
            filter_context.model_dump(exclude_defaults=True, exclude_none=True)
            if filter_context
            else {}
        ),
        "conversation": [message.model_dump(mode="json") for message in messages],
        "prior_findings": [message.text for message in messages if message.role == "assistant"],
    }
    if story_selection:
        context["process_story_selection"] = story_selection
    return context


def _resolve_story_selection(
    options: RuntimeQueryOptions,
    log_id: str,
    *,
    story_service_factory: Callable[[], Any] = ProcessStoryService,
    log_profile_service_factory: Callable[[], Any] = LogProfileService,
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
            story_service = story_service_factory()
            story = (
                story_service.get_for_log(
                    log_id,
                    include_ai_priority=True,
                    language=options.response_language or "English",
                )
                if options.story_projection == "ai_priority"
                else story_service.get_for_log(log_id)
            )
        else:
            story_service = story_service_factory()
            story = (
                story_service.get(
                    journey_id,
                    include_ai_priority=True,
                    language=options.response_language or "English",
                )
                if options.story_projection == "ai_priority"
                else story_service.get(journey_id)
            )
    except ProcessStoryError as exc:
        raise ValueError(str(exc)) from exc
    if story.generated_log_id != log_id:
        raise ValueError("The selected Journey belongs to a different generated event log.")
    if options.story_revision and story.story_revision != options.story_revision:
        raise StorySelectionChanged("The Process Story changed after this question was opened.")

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
            raise StorySelectionChanged("The selected stage is not part of this Process Story.")
        selection["stage"] = {
            "stage_id": stage.stage_id,
            "label": stage.label,
            "activity_names": stage.activity_names,
        }
    if finding_id := selection_ids.get("active_finding_id"):
        finding = next((item for item in story.findings if item.finding_id == finding_id), None)
        if finding is None:
            raise StorySelectionChanged("The selected finding is not part of this Process Story.")
        selection["finding"] = {
            "finding_id": finding.finding_id,
            "finding_type": finding.finding_type,
            "title": finding.title,
            "observed_fact": finding.observed_fact,
            "stage_ids": finding.stage_ids,
            "affected_case_count": finding.affected_case_count,
        }
    if case_id := selection_ids.get("active_case_id"):
        case = log_profile_service_factory().case_detail(log_id, case_id)
        if case is None:
            raise StorySelectionChanged("The selected case is not part of this generated event log.")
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
