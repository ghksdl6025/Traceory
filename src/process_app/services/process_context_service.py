from collections import Counter
import json
from typing import Any

from openai import OpenAI

from process_app.schemas.api_logs import LogProcessContext, LogUploadResponse
from process_app.services.app_settings_service import AppSettingsService
from process_app.services.log_service import LogService


class ProcessContextInferenceError(ValueError):
    pass


class ProcessContextService:
    def __init__(
        self,
        *,
        log_service: LogService | None = None,
        settings_service: AppSettingsService | None = None,
        client: OpenAI | None = None,
    ) -> None:
        self.log_service = log_service or LogService()
        self.settings_service = settings_service or AppSettingsService()
        self.client = client

    def infer(
        self,
        log_id: str,
        *,
        force: bool = False,
        language: str = "English",
    ) -> LogUploadResponse | None:
        log = self.log_service.get_log(log_id)
        if log is None:
            return None

        language = "German" if language == "German" else "English"
        if not force and _can_reuse_context(log, language):
            return log

        provider = self.settings_service.get_ai_provider() if hasattr(self.settings_service, "get_ai_provider") else "openai"
        api_key = self.settings_service.get_openai_api_key()
        if provider == "none" or (provider == "openai" and not api_key):
            raise ProcessContextInferenceError("AI is not configured.")

        prompt = _build_prompt(
            filename=log.original_filename,
            columns=log.columns,
            activities=_top_activities(log),
            language=language,
        )
        if self.client is not None:
            output_text = getattr(
                self.client.responses.create(model=self.settings_service.get_openai_model(), input=prompt),
                "output_text",
                "",
            )
        elif hasattr(self.settings_service, "generate_text"):
            output_text = self.settings_service.generate_text(prompt)
        else:
            output_text = getattr(
                OpenAI(api_key=api_key).responses.create(model=self.settings_service.get_openai_model(), input=prompt),
                "output_text",
                "",
            )
        payload = _load_json(output_text)
        context = LogProcessContext(
            summary=str(payload.get("summary") or "").strip(),
            language=language,
            source="ai",
            suggested_kpis=[
                str(item).strip()
                for item in payload.get("suggested_kpis", [])
                if str(item).strip()
            ][:6],
            suggested_kpi_definitions=[
                item
                for item in payload.get("suggested_kpi_definitions", [])
                if isinstance(item, dict)
            ][:6],
            suggested_case_filters=[
                item
                for item in payload.get("suggested_case_filters", [])
                if isinstance(item, dict)
            ][:6],
        )
        if not context.summary:
            raise ProcessContextInferenceError("AI returned an empty process context.")
        return self.log_service.save_process_context(log_id, context)


def _top_activities(log: LogUploadResponse) -> list[str]:
    activity_column = (
        log.column_mapping.activity_column
        if log.column_mapping
        else log.detected_activity_column
    )
    if not activity_column:
        return []

    counts: Counter[str] = Counter(
        str(value) for value in LogService().read_frame(log)[activity_column].dropna()
    )
    return [f"{label} ({count})" for label, count in counts.most_common(30)]


def _build_prompt(
    *,
    filename: str,
    columns: list[str],
    activities: list[str],
    language: str = "English",
) -> str:
    return (
        "You are a process mining analyst. Infer what business process an uploaded event log likely represents.\n"
        "Use only the filename, column names, and activity labels below. If uncertain, say so.\n\n"
        f"Filename: {filename}\n"
        f"Columns: {columns}\n"
        f"Top activity labels: {activities}\n\n"
        "Return JSON only:\n"
        "{\n"
        '  "summary": "one short user-facing process description",\n'
        '  "suggested_kpis": ["kpi 1", "kpi 2", "kpi 3", "kpi 4"],\n'
        '  "suggested_kpi_definitions": [\n'
        '    {"label": "Human label", "calculation": "case_share", "include_activities": ["exact activity label"], "match": "any", "description": "why useful"}\n'
        "  ],\n"
        '  "suggested_case_filters": [\n'
        '    {"label": "Human label", "group": "AI suggested", "description": "why useful", "include_terms": ["exact activity label"], "match": "any"}\n'
        "  ]\n"
        "}\n"
        "Return at least 4 suggested_kpis and at least 4 suggested_case_filters. "
        "Do not invent exact metrics. Every calculated KPI definition must use one supported calculation: "
        "case_share, average_case_duration, or average_time_between. Use only exact activity labels present above. "
        "For average_time_between provide from_activity and to_activity. "
        "Suggested case filters must use exact activity labels present in the log."
        f"\nWrite all user-facing JSON values in {language}."
    )


def _load_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```json"):
        cleaned = cleaned.removeprefix("```json").removesuffix("```").strip()
    elif cleaned.startswith("```"):
        cleaned = cleaned.removeprefix("```").removesuffix("```").strip()
    return json.loads(cleaned)


def _has_useful_context(log: LogUploadResponse) -> bool:
    summary = (log.process_context.summary if log.process_context else "").strip().lower()
    return bool(summary) and not summary.startswith("process context has not been inferred")


def _can_reuse_context(log: LogUploadResponse, language: str) -> bool:
    if not _has_useful_context(log):
        return False
    context = log.process_context
    if context is None or context.source == "user":
        return True
    if context.source == "unknown" and context.language is None:
        return language == "English"
    return context.language == language
