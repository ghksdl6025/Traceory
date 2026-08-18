from typing import Any, Callable, Literal

from process_app.schemas.api_runtime import RuntimeQueryRequest
from process_app.services.process_story_service import ProcessStoryService
from process_app.services.question_intent import story_fallback_intent

def _deterministic_runtime_fallback(
    request: RuntimeQueryRequest,
    *,
    story_service_factory: Callable[[], Any] = ProcessStoryService,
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
            story_service_factory().get(journey_id)
            if isinstance(journey_id, str) and journey_id and not journey_id.startswith("log:")
            else story_service_factory().get_for_log(request.log_id)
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
    intent = story_fallback_intent(question, active_finding_id=active_finding_id)
    if intent == "selected_observation" and any(
        phrase in question.casefold()
        for phrase in ("check first", "inspect first", "review first", "do first", "next check")
    ):
        return "unsupported"
    return intent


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
