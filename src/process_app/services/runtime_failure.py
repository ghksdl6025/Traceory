from typing import Any, Literal

from process_app.schemas.api_runs import RunFailureCode


def classify_runtime_failure(error_type: str, details: str) -> RunFailureCode:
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


def classify_runtime_failure_payload(payload: dict[str, Any]) -> RunFailureCode:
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
    return classify_runtime_failure("", details)


def runtime_failure_presentation(
    failure_code: RunFailureCode,
    *,
    language: Literal["English", "German"],
    fallback: tuple[str, str],
) -> tuple[str, str | None]:
    fallback_message, fallback_status = fallback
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
    return (german if language == "German" else english), None
