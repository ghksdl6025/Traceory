from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any

from agents import Runner
from openai import OpenAI

from pi_agents.data_relationship_agent import data_relationship_agent
from pi_schemas.data_relationship import DataRelationshipAgentOutput
from process_app.config import settings
from process_app.schemas.api_journeys import (
    AssistedProcessCandidate,
    DesiredProcessAssessment,
    ProcessAssistanceRequest,
    ProcessAssistanceResponse,
    ProcessCandidate,
)
from process_app.services.app_settings_service import AppSettingsService
from process_app.services.journey_service import JourneyService
from process_app.storage.file_store import write_json_atomic
from tools.business_file_tools import profile_business_file


PROFILE_VERSION = 1


class ProcessAssistanceService:
    def __init__(
        self,
        *,
        journey_service: JourneyService | None = None,
        settings_service: AppSettingsService | None = None,
        client: OpenAI | None = None,
    ) -> None:
        self.journeys = journey_service or JourneyService()
        self.settings = settings_service or AppSettingsService()
        self.client = client

    def assist(
        self,
        journey_id: str,
        request: ProcessAssistanceRequest,
    ) -> ProcessAssistanceResponse:
        journey = self.journeys.get(journey_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        draft = self.journeys.process_draft(journey_id)
        provider = self.settings.get_ai_provider() if hasattr(self.settings, "get_ai_provider") else "openai"
        model = self.settings.get_ai_model() if hasattr(self.settings, "get_ai_model") else self.settings.get_openai_model()
        cache_path = self._cache_path(journey_id, journey.log_ids, request, model)
        if cache_path.exists():
            try:
                return ProcessAssistanceResponse.model_validate_json(
                    cache_path.read_text(encoding="utf-8")
                ).model_copy(update={"cache_hit": True})
            except (OSError, ValueError):
                cache_path.unlink(missing_ok=True)

        api_key = self.settings.get_openai_api_key()
        if provider == "none" or (provider == "openai" and not api_key):
            return _deterministic_response(journey_id, draft.candidates, request)

        try:
            if self.client is not None:
                prompt = _build_prompt(draft.candidates, request)
                output_text = getattr(self.client.responses.create(model=model, input=prompt), "output_text", "")
                result = _validated_ai_response(
                    journey_id,
                    draft.candidates,
                    request,
                    output_text,
                )
            else:
                output = Runner.run_sync(
                    data_relationship_agent.clone(model=model),
                    _build_relationship_prompt(journey, request, self.journeys),
                    max_turns=1,
                ).final_output
                if not isinstance(output, DataRelationshipAgentOutput):
                    output = DataRelationshipAgentOutput.model_validate(output)
                validated = self.journeys.validate_relationship_hypotheses(
                    journey_id,
                    output.relationship_hypotheses,
                )
                enriched = self.journeys.process_draft(journey_id)
                result = _relationship_agent_response(
                    journey_id,
                    enriched.candidates,
                    request,
                    output,
                    validated,
                )
        except Exception:
            return _deterministic_response(journey_id, draft.candidates, request)
        write_json_atomic(cache_path, result.model_dump(mode="json"))
        return result

    def _cache_path(
        self,
        journey_id: str,
        log_ids: list[str],
        request: ProcessAssistanceRequest,
        model: str,
    ) -> Path:
        logs = [self.journeys.logs.get_log(log_id) for log_id in log_ids]
        payload = {
            "profile_version": PROFILE_VERSION,
            "journey_id": journey_id,
            "files": sorted(
                (log.content_hash or log.log_id, log.version)
                for log in logs
                if log is not None
            ),
            "language": request.language,
            "model": model,
            "desired_process": (request.desired_process or "").strip(),
        }
        key = sha256(
            json.dumps(payload, sort_keys=True).encode("utf-8")
        ).hexdigest()
        return settings.data_dir / "analysis_cache" / "process_assistance" / f"{key}.json"


def _deterministic_response(
    journey_id: str,
    candidates: list[ProcessCandidate],
    request: ProcessAssistanceRequest,
) -> ProcessAssistanceResponse:
    desired = (request.desired_process or "").strip()
    match = _best_text_match(desired, candidates) if desired else None
    return ProcessAssistanceResponse(
        journey_id=journey_id,
        source="deterministic",
        candidates=[
            AssistedProcessCandidate(
                candidate_id=item.candidate_id,
                title=item.title,
                summary=item.summary,
                evidence_score=item.completeness_score,
                source_filenames=item.source_filenames,
            )
            for item in candidates
        ],
        desired_process=(
            _assessment(desired, match, request.language) if desired else None
        ),
    )


def _validated_ai_response(
    journey_id: str,
    candidates: list[ProcessCandidate],
    request: ProcessAssistanceRequest,
    text: str,
) -> ProcessAssistanceResponse:
    payload = _load_json(text)
    by_id = {item.candidate_id: item for item in candidates}
    labels: list[AssistedProcessCandidate] = []
    for item in payload.get("candidates", []):
        candidate = by_id.get(str(item.get("candidate_id", "")))
        if candidate is None:
            continue
        labels.append(
            AssistedProcessCandidate(
                candidate_id=candidate.candidate_id,
                title=str(item.get("title") or candidate.title).strip(),
                summary=str(item.get("summary") or candidate.summary).strip(),
                evidence_score=candidate.completeness_score,
                source_filenames=candidate.source_filenames,
            )
        )
    labelled_ids = {item.candidate_id for item in labels}
    labels.extend(
        AssistedProcessCandidate(
            candidate_id=item.candidate_id,
            title=item.title,
            summary=item.summary,
            evidence_score=item.completeness_score,
            source_filenames=item.source_filenames,
        )
        for item in candidates
        if item.candidate_id not in labelled_ids
    )
    desired = (request.desired_process or "").strip()
    selected_id = str(payload.get("matched_candidate_id") or "")
    match = by_id.get(selected_id) or (_best_text_match(desired, candidates) if desired else None)
    return ProcessAssistanceResponse(
        journey_id=journey_id,
        source="ai",
        candidates=labels,
        desired_process=(
            _assessment(
                desired,
                match,
                request.language,
                str(payload.get("desired_process_summary") or "").strip(),
            )
            if desired
            else None
        ),
    )


def _relationship_agent_response(
    journey_id: str,
    candidates: list[ProcessCandidate],
    request: ProcessAssistanceRequest,
    output: DataRelationshipAgentOutput,
    validated_relationships,
) -> ProcessAssistanceResponse:
    labels = {
        frozenset(item.source_log_ids): item
        for item in output.process_hypotheses
    }
    assisted = []
    for candidate in candidates:
        label = labels.get(frozenset(candidate.source_log_ids))
        assisted.append(
            AssistedProcessCandidate(
                candidate_id=candidate.candidate_id,
                title=(label.title if label else candidate.title),
                summary=(label.summary if label else candidate.summary),
                evidence_score=candidate.completeness_score,
                source_filenames=candidate.source_filenames,
            )
        )
    desired = (request.desired_process or "").strip()
    match = _best_text_match(desired, candidates) if desired else None
    return ProcessAssistanceResponse(
        journey_id=journey_id,
        source="ai",
        candidates=assisted[:5],
        desired_process=_assessment(desired, match, request.language) if desired else None,
        validated_relationships=validated_relationships,
    )


def _build_relationship_prompt(
    journey,
    request: ProcessAssistanceRequest,
    service: JourneyService,
) -> str:
    files = []
    for log_id in journey.log_ids:
        log = service.logs.get_log(log_id)
        if log is None:
            continue
        files.append(
            {
                "log_id": log_id,
                "filename": log.original_filename,
                **profile_business_file(log.stored_path),
            }
        )
    return json.dumps(
        {
            "language": request.language,
            "desired_process": (request.desired_process or "").strip() or None,
            "files": files,
        },
        ensure_ascii=False,
    )

def _assessment(
    desired: str,
    candidate: ProcessCandidate | None,
    language: str,
    ai_summary: str = "",
) -> DesiredProcessAssessment:
    if candidate is None:
        summary = (
            "Die vorhandenen Dateien belegen diesen Prozess noch nicht zuverlässig."
            if language == "German"
            else "The current files do not reliably support this process yet."
        )
        return DesiredProcessAssessment(
            requested_process=desired,
            summary=ai_summary or summary,
            required_fields=[
                (
                    "Eine gemeinsame Vorgangskennung in den zu verbindenden Dateien"
                    if language == "German"
                    else "A shared item identifier in the files that should connect"
                ),
                (
                    "Mindestens zwei Datumsfelder für Arbeitsschritte"
                    if language == "German"
                    else "At least two date fields for work steps"
                ),
            ],
            required_relationships=[
                (
                    "Übereinstimmende Kennungswerte zwischen diesen Dateien"
                    if language == "German"
                    else "Matching identifier values between those files"
                )
            ],
        )

    required_fields: list[str] = []
    required_relationships: list[str] = []
    for gap in candidate.gaps:
        if gap.code == "missing_identifier":
            required_relationships.append(gap.message)
        else:
            required_fields.append(gap.message)
    summary = (
        f"Die vorhandenen Daten passen am ehesten zu „{candidate.title}“."
        if language == "German"
        else f'The closest supported process is "{candidate.title}".'
    )
    return DesiredProcessAssessment(
        requested_process=desired,
        matched_candidate_id=candidate.candidate_id,
        summary=ai_summary or summary,
        required_fields=required_fields,
        required_relationships=required_relationships,
    )


def _best_text_match(
    desired: str,
    candidates: list[ProcessCandidate],
) -> ProcessCandidate | None:
    wanted = _tokens(desired)
    if not wanted:
        return None
    scored = [
        (
            len(
                wanted
                & _tokens(
                    " ".join(
                        [
                            candidate.title,
                            *candidate.source_filenames,
                            *(stage.activity_name for stage in candidate.stages),
                        ]
                    )
                )
            ),
            candidate,
        )
        for candidate in candidates
    ]
    score, candidate = max(scored, key=lambda item: item[0], default=(0, None))
    return candidate if score else None


def _tokens(value: str) -> set[str]:
    return {
        token[:-1] if token.endswith("s") and len(token) > 3 else token
        for token in re.findall(r"[a-z0-9äöüß]+", value.casefold())
        if len(token) > 2
    }


def _build_prompt(
    candidates: list[ProcessCandidate],
    request: ProcessAssistanceRequest,
) -> str:
    evidence = [
        {
            "candidate_id": item.candidate_id,
            "current_title": item.title,
            "current_summary": item.summary,
            "files": item.source_filenames,
            "stages": [stage.activity_name for stage in item.stages],
            "relationships": [
                {
                    "left_file": relation.left_filename,
                    "left_field": relation.left_column,
                    "right_file": relation.right_filename,
                    "right_field": relation.right_column,
                }
                for relation in item.relationships
            ],
            "gaps": [gap.model_dump(mode="json") for gap in item.gaps],
        }
        for item in candidates
    ]
    return (
        "Label existing process candidates for a non-technical spreadsheet user. "
        "Use only the supplied evidence. Never invent a file, field, relationship, "
        "stage, metric, or process candidate. Return JSON only with keys: "
        "candidates (candidate_id, title, summary), matched_candidate_id, "
        "desired_process_summary. matched_candidate_id must be null or one supplied ID. "
        f"Write user-facing text in {request.language}.\n"
        f"Desired process: {(request.desired_process or '').strip() or 'not specified'}\n"
        f"Evidence: {json.dumps(evidence, ensure_ascii=False)}"
    )


def _load_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.removeprefix("```json").removeprefix("```")
        cleaned = cleaned.removesuffix("```").strip()
    return json.loads(cleaned)
