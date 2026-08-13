"""Deterministic Process Story projection for built Journeys."""

from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

import pandas as pd
from openai import OpenAI, OpenAIError
from pydantic import BaseModel

from pi_schemas.evidence import EvidenceRef
from process_app.schemas.api_process_story import (
    ConfidenceAssessment,
    Limitation,
    ProcessFinding,
    ProcessPerspective,
    ProcessScope,
    ProcessStage,
    ProcessStory,
    SegmentConcentration,
    StoryBusinessContext,
    StoryPriority,
    StoryProvenance,
)
from process_app.schemas.api_journeys import (
    FindingMeasure,
    FindingRemeasureResponse,
    FindingReviewRecord,
)
from process_app.services.analysis_cache import AnalysisCache
from process_app.services.app_settings_service import AppSettingsService
from process_app.services.journey_service import JourneyService
from process_app.services.log_profile_service import LogProfileService, detect_log_mapping
from process_app.services.log_service import LogService
from process_app.services.process_story_graph import (
    activity_order as _activity_order,
    representative_variant as _representative_variant,
    stages as _stages,
    transitions as _transitions,
)
from process_app.services.process_story_ai_contracts import (
    AIBusinessContext as _AIBusinessContext,
    AILeadSelection as _AILeadSelection,
    AISolutionVerification as _AISolutionVerification,
    output_uses_requested_language as _output_uses_requested_language,
    sanitize_hypothesis as _sanitize_hypothesis,
    solution_uses_direct_language as _solution_uses_direct_language,
)
from process_app.services.process_story_business_context import (
    BUSINESS_CONTEXT_PROMPT_VERSION,
    business_context_prompt as _business_context_prompt,
    validated_business_context as _validated_business_context,
)
from process_app.services.process_story_ai_prompts import (
    priority_prompt as _priority_prompt,
    solution_verification_prompt as _solution_verification_prompt,
)
from process_app.services.process_story_ai_priority import (
    AI_PRIORITY_PROMPT_VERSION,
    inference_feedback as _inference_feedback,
    validated_ai_priority as _validated_ai_priority,
    with_verified_solutions as _with_verified_solutions,
)
from process_app.services.process_story_terminal_outcomes import (
    outcome_findings as _outcome_findings,
    terminal_outcome_summary as _terminal_outcome_summary,
)
from tools.event_log_tools import detect_rework_loops_core
from tools.process_mining_core import ordered_events


STAGE_GROUPING_VERSION = "1.2"
FINDING_ALGORITHM_VERSION = "rework-long-wait-v10"
RANK_IMPACT_WEIGHT = 0.50
RANK_MAGNITUDE_WEIGHT = 0.30
RANK_CONFIDENCE_WEIGHT = 0.20
REWORK_MAGNITUDE_SATURATION = 0.25
LONG_WAIT_MIN_SAMPLES = 5
LONG_WAIT_IQR_MULTIPLIER = 1.5
LONG_WAIT_MEDIAN_MULTIPLIER = 2
LONG_WAIT_MAGNITUDE_SATURATION = 3
MAX_EVIDENCE_REFS = 5
MIN_SEGMENT_CASES = 5
MIN_SEGMENT_AFFECTED = 2
MIN_SEGMENT_LIFT = 1.5
MAX_SEGMENT_VALUES = 50


def _with_story_revision(
    story: ProcessStory,
    projection: Literal["base", "ai_priority"] = "base",
) -> ProcessStory:
    """Stamp the exact Story projection shown to a caller with a stable revision."""
    payload = story.model_dump(
        mode="json",
        exclude={"story_revision", "story_projection", "generated_at"},
    )
    revision = sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:16]
    if story.story_revision == revision and story.story_projection == projection:
        return story
    return story.model_copy(update={
        "story_revision": revision,
        "story_projection": projection,
    })


class ProcessStoryError(ValueError):
    """Expected Process Story API failure with a stable error code."""

    def __init__(self, status_code: int, error_code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code


class ProcessStoryService:
    """Build and cache a read-only story from a confirmed Journey event log."""

    def __init__(
        self,
        journey_service: JourneyService | None = None,
        log_service: LogService | None = None,
        cache: AnalysisCache | None = None,
        settings_service: AppSettingsService | None = None,
        ai_client: OpenAI | None = None,
    ) -> None:
        self.journeys = journey_service or JourneyService()
        self.logs = log_service or LogService()
        self.cache = cache or AnalysisCache()
        self.settings = settings_service or AppSettingsService()
        self.ai_client = ai_client

    def get(
        self,
        journey_id: str,
        *,
        include_ai_priority: bool = False,
        language: str = "English",
    ) -> ProcessStory:
        journey = self.journeys.get(journey_id)
        if journey is None:
            raise ProcessStoryError(404, "journey_not_found", "Journey was not found.")
        if journey.status != "built":
            raise ProcessStoryError(
                409,
                "journey_not_built",
                "Build the Journey before viewing its process story.",
            )
        if not journey.generated_log_id:
            raise ProcessStoryError(
                409,
                "generated_log_not_available",
                "The built Journey does not have a generated event log.",
            )

        log = self.logs.get_log(journey.generated_log_id)
        if log is None or not Path(log.stored_path).exists():
            raise ProcessStoryError(
                409,
                "generated_log_not_available",
                "The generated event log is no longer available.",
            )

        provenance = _provenance(journey, log.content_hash or log.log_id)
        parameters = {
            "story_schema_version": "1.0",
            "journey_id": journey.journey_id,
            "generated_log_content_hash": provenance.generated_log_content_hash,
            "confirmed_steps_fingerprint": provenance.confirmed_steps_fingerprint,
            "confirmed_relationships_fingerprint": provenance.confirmed_relationships_fingerprint,
            "finding_algorithm_version": FINDING_ALGORITHM_VERSION,
            "stage_grouping_version": STAGE_GROUPING_VERSION,
        }
        cached = self.cache.get(log, "process_story", parameters, ProcessStory)
        if cached is None:
            with self.cache.lock(log, "process_story", parameters):
                cached = self.cache.get(log, "process_story", parameters, ProcessStory)
                if cached is None:
                    try:
                        frame = self.logs.read_frame(log)
                        cached = _compose_story(journey, frame, provenance)
                    except (OSError, ValueError, KeyError) as error:
                        raise ProcessStoryError(
                            422,
                            "confirmed_mapping_required",
                            f"The confirmed Journey mapping cannot produce a process story: {error}",
                        ) from error
                    cached = self.cache.set(log, "process_story", parameters, cached)
        story = cached
        result = self._prioritize(log, story, language, journey.finding_reviews) if include_ai_priority else story
        return _with_story_revision(
            result,
            "ai_priority" if include_ai_priority else "base",
        )


    def get_for_log(
        self,
        log_id: str,
        *,
        include_ai_priority: bool = False,
        language: str = "English",
    ) -> ProcessStory:
        log = self.logs.get_log(log_id)
        if log is None or not Path(log.stored_path).exists():
            raise ProcessStoryError(404, "log_not_found", "Event log was not found.")

        frame = self.logs.read_frame(log)
        mapping = log.column_mapping or detect_log_mapping(list(frame.columns))
        required = [mapping.case_id_column, mapping.activity_column, mapping.timestamp_column]
        if any(not column or column not in frame.columns for column in required):
            raise ProcessStoryError(
                409,
                "column_mapping_required",
                "Confirm the case, activity, and timestamp columns before opening the process story.",
            )

        normalized = frame.copy()
        normalized["case_id"] = frame[mapping.case_id_column]
        normalized["activity"] = frame[mapping.activity_column]
        normalized["timestamp"] = frame[mapping.timestamp_column]
        normalized["source_log_id"] = log.log_id
        normalized["source_file"] = frame.get("source_file", log.original_filename)
        normalized["source_row_number"] = frame.get(
            "source_row_number",
            range(log.source_row_offset, log.source_row_offset + len(frame)),
        )
        source = SimpleNamespace(
            journey_id=f"log:{log.log_id}",
            generated_log_id=log.log_id,
            log_ids=[log.log_id],
            case_label=(log.process_context.case_label if log.process_context else "") or "Item",
            story_title=f"{((log.process_context.process_name if log.process_context else '') or log.original_filename)} process story",
            confirmed_steps=[],
            confirmed_relationship=None,
            confirmed_relationships=[],
        )
        provenance = _provenance(source, log.content_hash or log.log_id)
        profile = LogProfileService().profile(log_id)
        validation_issues = profile.validation_issues if profile else []
        parameters = {
            "story_schema_version": "1.0",
            "source": "event_log",
            "generated_log_content_hash": provenance.generated_log_content_hash,
            "column_mapping": mapping.model_dump(mode="json"),
            "process_name": source.story_title,
            "case_label": source.case_label,
            "source_validation": [f"{issue.severity}:{issue.code}" for issue in validation_issues],
            "finding_algorithm_version": FINDING_ALGORITHM_VERSION,
            "stage_grouping_version": STAGE_GROUPING_VERSION,
        }
        review_journey = self.journeys.get_by_generated_log(log_id)
        reviews = review_journey.finding_reviews if review_journey else {}

        def build_story() -> ProcessStory:
            try:
                built = _compose_story(
                    source,
                    normalized,
                    provenance,
                    confirmed_by_user=bool(log.column_mapping),
                )
            except (OSError, ValueError, KeyError) as error:
                raise ProcessStoryError(
                    422,
                    "invalid_event_log",
                    f"The mapped event log cannot produce a process story: {error}",
                ) from error
            if not validation_issues:
                return built
            warning_reasons = [issue.observed or issue.message for issue in validation_issues]
            return built.model_copy(update={
                "lifecycle_status": "degraded",
                "confidence": built.confidence.model_copy(update={
                    "level": "medium" if built.confidence.level == "high" else built.confidence.level,
                    "score": min(built.confidence.score, 0.75),
                    "reasons": built.confidence.reasons + warning_reasons,
                }),
                "limitations": built.limitations + [
                    Limitation(code=f"source_{issue.code}", message=issue.observed or issue.message)
                    for issue in validation_issues
                ],
            })

        story = self.cache.get_or_compute(
            log,
            "process_story",
            parameters,
            ProcessStory,
            build_story,
        )
        result = self._prioritize(log, story, language, reviews) if include_ai_priority else story
        return _with_story_revision(
            result,
            "ai_priority" if include_ai_priority else "base",
        )

    def _prioritize(
        self,
        log,
        story: ProcessStory,
        language: str,
        reviews: dict[str, FindingReviewRecord] | None = None,
    ) -> ProcessStory:
        language = "German" if language == "German" else "English"
        provider = self.settings.get_ai_provider() if hasattr(self.settings, "get_ai_provider") else "openai"
        api_key = self.settings.get_openai_api_key()
        if provider == "none" or (provider == "openai" and not api_key):
            return story
        model = self.settings.get_ai_model() if hasattr(self.settings, "get_ai_model") else self.settings.get_openai_model()
        story = self._with_business_context(log, story, language, provider, model, api_key)
        if not story.findings:
            return story
        feedback = _inference_feedback(reviews or {})
        parameters = {
            "candidate_set_fingerprint": story.priority.candidate_set_fingerprint,
            "provider": provider,
            "model": model,
            "prompt_version": AI_PRIORITY_PROMPT_VERSION,
            "business_context_prompt_version": BUSINESS_CONTEXT_PROMPT_VERSION,
            "finding_algorithm_version": story.provenance.finding_algorithm_version,
            "language": language,
            "inference_feedback": feedback,
        }
        cached = self.cache.get(log, "process_story_priority", parameters, ProcessStory)
        if cached is not None:
            return cached
        try:
            output_text = self._generate_text(
                _priority_prompt(story, language, feedback), model, api_key, _AILeadSelection
            )
            priority, inference = _validated_ai_priority(
                story,
                output_text,
                model,
                language,
            )
            if inference and inference.solution_options:
                try:
                    verification = self._generate_text(
                        _solution_verification_prompt(story, priority.finding_id, inference),
                        model,
                        api_key,
                        _AISolutionVerification,
                    )
                    inference = _with_verified_solutions(inference, verification)
                except (ValueError, TypeError, OSError, RuntimeError, OpenAIError):
                    inference = inference.model_copy(update={"solution_options": []})
        except (ValueError, TypeError):
            priority = story.priority.model_copy(
                update={
                    "status": "invalid",
                    "ai_model": model,
                    "ai_prompt_version": AI_PRIORITY_PROMPT_VERSION,
                }
            )
            invalid = story.model_copy(update={"priority": priority})
            return self.cache.set(log, "process_story_priority", parameters, invalid)
        except (OSError, RuntimeError, OpenAIError):
            priority = story.priority.model_copy(
                update={
                    "status": "failed",
                    "ai_model": model,
                    "ai_prompt_version": AI_PRIORITY_PROMPT_VERSION,
                }
            )
            return story.model_copy(update={"priority": priority})
        prioritized = story.model_copy(
            update={
                "priority_finding_id": priority.finding_id,
                "priority": priority,
                "inference": inference,
            }
        )
        return self.cache.set(log, "process_story_priority", parameters, prioritized)

    def _with_business_context(
        self,
        log,
        story: ProcessStory,
        language: str,
        provider: str,
        model: str,
        api_key: str | None,
    ) -> ProcessStory:
        parameters = {
            "provider": provider,
            "model": model,
            "prompt_version": BUSINESS_CONTEXT_PROMPT_VERSION,
            "language": language,
        }
        try:
            frame = self.logs.read_frame(log)
            if not {"case_id", "activity", "timestamp"} <= set(frame.columns):
                return story
            work = frame.dropna(subset=["case_id", "activity"]).copy()
            work["case_id"] = work["case_id"].astype(str)
            work["activity"] = work["activity"].astype(str)
            work["timestamp"] = pd.to_datetime(work["timestamp"], errors="coerce")
            if "source_log_id" not in work:
                work["source_log_id"] = log.log_id
            if "source_file" not in work:
                work["source_file"] = log.original_filename
            if "source_row_number" not in work:
                work["source_row_number"] = range(
                    log.source_row_offset,
                    log.source_row_offset + len(work),
                )
            context = self.cache.get(log, "process_story_business_context", parameters, StoryBusinessContext)
            if context is None:
                end_counts = ordered_events(work).groupby("case_id", sort=False)["activity"].last().value_counts().to_dict()
                output = self._generate_text(
                    _business_context_prompt(story, end_counts, language),
                    model,
                    api_key,
                    _AIBusinessContext,
                )
                context = _validated_business_context(story, output, model)
                self.cache.set(log, "process_story_business_context", parameters, context)
        except (AttributeError, ValueError, TypeError, OSError, RuntimeError, OpenAIError):
            return story
        return _with_outcome_findings(story, work, context)

    def _generate_text(
        self,
        prompt: str,
        model: str,
        api_key: str | None,
        schema: type[BaseModel] | None = None,
    ) -> str:
        if self.ai_client is not None:
            return getattr(self.ai_client.responses.create(model=model, input=prompt), "output_text", "")
        if schema is not None and hasattr(self.settings, "generate_structured"):
            return self.settings.generate_structured(prompt, schema, timeout=30.0)
        if hasattr(self.settings, "generate_text"):
            return self.settings.generate_text(prompt, timeout=30.0)
        if schema is not None:
            parsed = OpenAI(api_key=api_key, timeout=30.0, max_retries=0).responses.parse(
                model=model,
                input=prompt,
                text_format=schema,
                **({"reasoning": {"effort": "minimal"}} if model.startswith("gpt-5") else {}),
            ).output_parsed
            return parsed.model_dump_json() if parsed else ""
        return getattr(
            OpenAI(api_key=api_key, timeout=30.0, max_retries=0).responses.create(model=model, input=prompt),
            "output_text",
            "",
        )


def compare_finding_review(
    review: FindingReviewRecord,
    baseline_story: ProcessStory,
    followup_story: ProcessStory,
) -> FindingRemeasureResponse:
    """Compare one saved deterministic measure with a later compatible Story."""
    baseline_finding = next(
        (item for item in baseline_story.findings if item.finding_id == review.finding_id),
        None,
    )
    unit = "seconds" if review.baseline.metric_reference.startswith("long_wait:") else "share"
    baseline = _finding_measure(baseline_story, baseline_finding, unit)
    base = {
        "finding_id": review.finding_id,
        "metric_reference": review.baseline.metric_reference,
        "baseline": baseline,
    }
    incompatibility = _remeasure_incompatibility(
        review, baseline_story, followup_story, baseline_finding
    )
    if incompatibility:
        return FindingRemeasureResponse(
            **base,
            status="not_comparable",
            reason=incompatibility,
            limitations=["No change or improvement is calculated for incompatible scopes."],
        )

    followup_finding = next(
        (item for item in followup_story.findings if item.finding_id == review.finding_id),
        None,
    )
    followup = _finding_measure(followup_story, followup_finding, unit)
    if followup_finding is None or baseline.value is None or followup.value is None:
        return FindingRemeasureResponse(
            **base,
            status="missing",
            followup=followup,
            reason="The same review signal was not found in the follow-up data.",
            limitations=["A missing signal is not treated as zero or as proof of improvement."],
        )

    change = followup.value - baseline.value
    direction = "unchanged" if abs(change) < 1e-9 else "increased" if change > 0 else "decreased"
    percentage = None if baseline.value == 0 else change / baseline.value * 100
    expected = review.expected_direction
    assessment = "not_assessed"
    if expected == "maintain" and direction == "unchanged":
        assessment = "maintained"
    elif expected in {"increase", "decrease"}:
        assessment = "improved" if direction == f"{expected}d" else "moved_away"
    return FindingRemeasureResponse(
        **base,
        status="comparable",
        followup=followup,
        absolute_change=change,
        percentage_change=percentage,
        direction=direction,
        assessment=assessment,
        limitations=[
            "This before-and-after comparison shows change only; it does not establish a cause or business impact."
        ],
    )


def _finding_measure(
    story: ProcessStory,
    finding: ProcessFinding | None,
    unit: str,
) -> FindingMeasure:
    value = None
    affected_count = None
    evidence_refs = []
    if finding is not None:
        affected_count = finding.affected_case_count
        evidence_refs = finding.evidence_refs
        value = (
            finding.comparison.flagged_median_waiting_seconds
            if unit == "seconds" and finding.comparison
            else finding.affected_case_count / story.scope.case_count
            if unit == "share" and story.scope.case_count
            else None
        )
    return FindingMeasure(
        log_id=story.generated_log_id,
        start_at=story.scope.start_at,
        end_at=story.scope.end_at,
        value=value,
        unit=unit,
        population_count=story.scope.case_count,
        affected_count=affected_count,
        evidence_refs=evidence_refs,
    )


def _remeasure_incompatibility(
    review: FindingReviewRecord,
    baseline_story: ProcessStory,
    followup_story: ProcessStory,
    baseline_finding: ProcessFinding | None,
) -> str | None:
    if baseline_story.generated_log_id == followup_story.generated_log_id:
        return "Choose a different generated log for the follow-up."
    if baseline_finding is None:
        return "The saved baseline finding is no longer available."
    if review.finding_algorithm_version != baseline_story.provenance.finding_algorithm_version:
        return "The baseline finding algorithm changed after this review was saved."
    if baseline_story.provenance.finding_algorithm_version != followup_story.provenance.finding_algorithm_version:
        return "The baseline and follow-up use different finding algorithms."
    if baseline_story.provenance.stage_grouping_version != followup_story.provenance.stage_grouping_version:
        return "The baseline and follow-up use different process-stage definitions."
    if not baseline_story.perspective.confirmed_by_user or not followup_story.perspective.confirmed_by_user:
        return "Both process perspectives must be user-confirmed before they can be compared."
    if baseline_story.perspective.case_label.casefold() != followup_story.perspective.case_label.casefold():
        return "The baseline and follow-up track different kinds of work."
    expected_metric = f"{baseline_finding.finding_type}:{':'.join(baseline_finding.stage_ids)}"
    if review.baseline.metric_reference != expected_metric:
        return "The saved metric definition no longer matches the baseline finding."
    if not baseline_story.scope.end_at or not followup_story.scope.start_at:
        return "Both scopes need dated events before a later comparison can be made."
    if followup_story.scope.start_at <= baseline_story.scope.end_at:
        return "The follow-up period must begin after the baseline period ends."
    return None


def _compose_story(
    journey,
    frame: pd.DataFrame,
    provenance: StoryProvenance,
    *,
    confirmed_by_user: bool = True,
) -> ProcessStory:
    required = {"case_id", "activity", "timestamp"}
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"Missing generated event-log columns: {', '.join(missing)}.")

    work = frame.dropna(subset=["case_id", "activity"]).copy()
    work["case_id"] = work["case_id"].astype(str).str.strip()
    work["activity"] = work["activity"].astype(str).str.strip()
    work = work[(work["case_id"] != "") & (work["activity"] != "")]
    if work.empty:
        raise ValueError("The generated event log has no usable events.")

    work["timestamp"] = pd.to_datetime(work["timestamp"], errors="coerce")
    timed = work.dropna(subset=["timestamp"]).copy()
    limitations: list[Limitation] = []
    if len(timed) != len(work):
        limitations.append(
            Limitation(
                code="timestamp_rows_excluded",
                message="Some events were left out of timing because their dates could not be used.",
            )
        )
    if timed.empty:
        limitations.append(
            Limitation(
                code="duration_unavailable",
                message="Waiting times are unavailable because no usable dates were found.",
            )
        )

    primary_variant = _representative_variant(work)
    activity_order = _activity_order(journey, work, primary_variant)
    stages = _stages(activity_order, work, timed)
    transitions = _transitions(activity_order, timed)
    stage_ids = {stage.label: stage.stage_id for stage in stages}
    primary_path_stage_ids = [
        stage_ids[activity] for activity in primary_variant if activity in stage_ids
    ]
    primary_stage_id_set = set(primary_path_stage_ids)
    branch_stage_ids = [
        stage.stage_id for stage in stages if stage.stage_id not in primary_stage_id_set
    ]
    transition_samples = sum(transition.event_count for transition in transitions)
    if transition_samples < 5:
        limitations.append(
            Limitation(
                code="limited_transition_evidence",
                message="There are too few observed connections for a stable process view.",
            )
        )
    if len(stages) > 9:
        limitations.append(
            Limitation(
                code="ungrouped_stages",
                message=(
                    f"The process contains {len(stages)} observed steps. The map shows "
                    "the most-used routes first; increase Routes shown for more detail."
                ),
            )
        )

    scope = ProcessScope(
        source_log_ids=journey.log_ids,
        case_count=int(work["case_id"].nunique()),
        event_count=len(work),
        start_at=_timestamp_iso(timed["timestamp"].min()) if not timed.empty else None,
        end_at=_timestamp_iso(timed["timestamp"].max()) if not timed.empty else None,
    )
    long_wait_findings, long_wait_limitations = _long_wait_findings(
        work, stages, scope.case_count
    )
    limitations.extend(long_wait_limitations)
    findings = _sort_findings(_attach_segment_concentrations(
        _rework_findings(work, stages, scope.case_count) + long_wait_findings,
        work,
    ))
    priority = _deterministic_priority(findings)
    degraded = bool(limitations)
    confidence_score = 0.8 if degraded else 1.0
    confidence = ConfidenceAssessment(
        level="medium" if degraded else "high",
        score=confidence_score,
        reasons=(
            ["Confirmed Journey mappings and steps were used."]
            + [limitation.message for limitation in limitations]
        ),
    )
    return ProcessStory(
        journey_id=journey.journey_id,
        generated_log_id=journey.generated_log_id,
        title=getattr(journey, "story_title", f"{journey.case_label} process story"),
        summary=(
            f"{len(stages)} steps were observed across {scope.case_count:,} items."
        ),
        lifecycle_status="degraded" if degraded else "ready",
        perspective=ProcessPerspective(
            case_label=journey.case_label,
            case_id_source=("generated Journey event log case_id" if confirmed_by_user else "mapped event-log case ID column"),
            activity_source=("user-confirmed Journey steps" if confirmed_by_user else "mapped event-log activity column"),
            timestamp_source=("user-confirmed Journey steps" if confirmed_by_user else "mapped event-log timestamp column"),
            confirmed_by_user=confirmed_by_user,
        ),
        scope=scope,
        confidence=confidence,
        stages=stages,
        transitions=transitions,
        primary_path_stage_ids=primary_path_stage_ids,
        branch_stage_ids=branch_stage_ids,
        findings=findings,
        priority_finding_id=priority.finding_id,
        priority=priority,
        terminal_outcome_summary=_terminal_outcome_summary(work, scope.case_count),
        limitations=limitations,
        provenance=provenance,
        generated_at=datetime.now(UTC).isoformat(),
    )


def _rework_findings(
    work: pd.DataFrame,
    stages: list[ProcessStage],
    total_case_count: int,
) -> list[ProcessFinding]:
    """Project the existing rework detector output into evidence-backed findings."""
    detections = detect_rework_loops_core(event_log=work)
    stage_ids = {stage.label: stage.stage_id for stage in stages}
    patterns: dict[tuple[str, ...], dict] = {}

    for detection in detections:
        case_id = detection["case_id"]
        for repeated in detection["repeated_activities"]:
            activity = repeated["activity"]
            _add_rework_pattern(
                patterns,
                ("repeated", activity),
                case_id,
                repeated["count"] - 1,
            )
        for loop in detection["two_step_loops"]:
            _add_rework_pattern(
                patterns,
                ("return", loop["from_activity"], loop["via_activity"]),
                case_id,
                loop["count"],
            )

    findings = [
        _rework_finding(pattern, value, work, stage_ids, total_case_count)
        for pattern, value in patterns.items()
    ]
    return _sort_findings(findings)


def _long_wait_findings(
    work: pd.DataFrame,
    stages: list[ProcessStage],
    total_case_count: int,
) -> tuple[list[ProcessFinding], list[Limitation]]:
    """Find statistically unusual waits on direct, timestamped transitions."""
    ordered = ordered_events(work)
    grouped = ordered.groupby("case_id", sort=False)
    pairs = pd.DataFrame(
        {
            "case_id": ordered["case_id"].astype(str),
            "source": ordered["activity"].astype(str),
            "target": grouped["activity"].shift(-1),
            "source_time": ordered["timestamp"],
            "target_time": grouped["timestamp"].shift(-1),
        }
    ).dropna(subset=["target"])
    provenance_columns = [
        column
        for column in ("source_log_id", "source_file", "source_row_number", "_source_order")
        if column in ordered.columns
    ]
    for column in provenance_columns:
        pairs[f"target_{column}"] = grouped[column].shift(-1).loc[pairs.index]
    pairs["waiting_seconds"] = (pairs["target_time"] - pairs["source_time"]).dt.total_seconds()
    invalid = pairs["waiting_seconds"].isna() | pairs["waiting_seconds"].lt(0)
    excluded = pairs.loc[invalid].groupby(["source", "target"], sort=False).size()
    observations = pairs.loc[~invalid].copy()
    statistics = observations.groupby(["source", "target"], sort=False)["waiting_seconds"].agg(
        sample_count="size",
        median="median",
        q1=lambda values: values.quantile(0.25),
        q3=lambda values: values.quantile(0.75),
        p90=lambda values: values.quantile(0.90),
    )

    stage_ids = {stage.label: stage.stage_id for stage in stages}
    findings: list[ProcessFinding] = []
    insufficient_edges = 0
    zero_baseline_edges = 0
    for edge, stats in statistics.sort_index().iterrows():
        sample_count = int(stats["sample_count"])
        if sample_count < LONG_WAIT_MIN_SAMPLES:
            insufficient_edges += 1
            continue
        median = float(stats["median"])
        q1, q3 = float(stats["q1"]), float(stats["q3"])
        iqr = q3 - q1
        if median == 0 and iqr == 0:
            zero_baseline_edges += 1
            continue
        threshold = max(
            q3 + LONG_WAIT_IQR_MULTIPLIER * iqr,
            median * LONG_WAIT_MEDIAN_MULTIPLIER,
        )
        edge_rows = observations[
            observations["source"].eq(edge[0]) & observations["target"].eq(edge[1])
        ]
        affected_rows = edge_rows[edge_rows["waiting_seconds"].gt(threshold)]
        typical_rows = edge_rows[edge_rows["waiting_seconds"].le(threshold)]
        affected = [
            {
                "case_id": str(row["case_id"]),
                "waiting_seconds": float(row["waiting_seconds"]),
                "target_row": {
                    column: row.get(f"target_{column}") for column in provenance_columns
                },
            }
            for _, row in affected_rows.iterrows()
        ]
        if affected:
            findings.append(
                _long_wait_finding(
                    edge=edge,
                    sample_count=sample_count,
                    affected=affected,
                    excluded_count=int(excluded.get(edge, 0)),
                    median=median,
                    p90=float(stats["p90"]),
                    threshold=threshold,
                    typical_case_count=int(typical_rows["case_id"].nunique()),
                    typical_median_waiting_seconds=(
                        float(typical_rows["waiting_seconds"].median()) if not typical_rows.empty else None
                    ),
                    edge_rows=edge_rows,
                    work=work,
                    stage_ids=stage_ids,
                    total_case_count=total_case_count,
                )
            )

    limitations: list[Limitation] = []
    excluded_count = int(excluded.sum())
    if excluded_count:
        limitations.append(
            Limitation(
                code="long_wait_transitions_excluded",
                message=(
                    f"{excluded_count} connections were left out of waiting-time checks "
                    "because their dates were missing or out of order."
                ),
            )
        )
    if insufficient_edges:
        limitations.append(
            Limitation(
                code="long_wait_insufficient_samples",
                message=(
                    f"{insufficient_edges} connections did not have enough timing "
                    "examples to compare reliably."
                ),
            )
        )
    if zero_baseline_edges:
        limitations.append(
            Limitation(
                code="long_wait_zero_baseline",
                message=(
                    f"{zero_baseline_edges} connections were usually recorded at the "
                    "same time, so unusual waits could not be compared reliably."
                ),
            )
        )
    return _sort_findings(findings), limitations


def _long_wait_finding(
    *,
    edge: tuple[str, str],
    sample_count: int,
    affected: list[dict],
    excluded_count: int,
    median: float,
    p90: float,
    threshold: float,
    typical_case_count: int,
    typical_median_waiting_seconds: float | None,
    edge_rows: pd.DataFrame,
    work: pd.DataFrame,
    stage_ids: dict[str, str],
    total_case_count: int,
) -> ProcessFinding:
    """Create one evidence-backed finding for an unusual direct transition wait."""
    source, target = edge
    case_ids = sorted({item["case_id"] for item in affected})
    max_wait = max(item["waiting_seconds"] for item in affected)
    excess_ratio = (max_wait - threshold) / threshold if threshold else 0.0
    confidence = _long_wait_confidence(sample_count, excluded_count, affected)
    rank_score = round(
        RANK_IMPACT_WEIGHT * len(case_ids) / total_case_count
        + RANK_MAGNITUDE_WEIGHT
        * min(excess_ratio / LONG_WAIT_MAGNITUDE_SATURATION, 1)
        + RANK_CONFIDENCE_WEIGHT * confidence.score,
        6,
    )
    trend_rows = edge_rows.assign(period=edge_rows["target_time"].dt.to_period("M").astype(str))
    trend = [
        {
            "period": str(period),
            "sample_count": int(len(rows)),
            "median_waiting_seconds": float(rows["waiting_seconds"].median()),
            "flagged_count": int(rows["waiting_seconds"].gt(threshold).sum()),
        }
        for period, rows in trend_rows.groupby("period", sort=True)
    ]
    typical_work = work[~work["case_id"].astype(str).isin(case_ids)]
    flagged_work = work[work["case_id"].astype(str).isin(case_ids)]
    return ProcessFinding(
        finding_id=f"long-wait-{sha256('|'.join(edge).encode()).hexdigest()[:12]}",
        finding_type="long_wait",
        title=f"Check wait: {source} → {target}",
        title_de=f"Wartezeit prüfen: {source} → {target}",
        observed_fact=(
            f"{len(case_ids)} items ({len(case_ids) / total_case_count:.1%}) waited more "
            f"than {_format_duration(threshold)} after {source} before reaching {target}."
        ),
        observed_fact_de=(
            f"{len(case_ids)} Vorgänge ({len(case_ids) / total_case_count:.1%}) warteten nach "
            f"{source} länger als {_format_duration_de(threshold)}, bevor sie {target} erreichten."
        ),
        severity=_severity(rank_score),
        rank_score=rank_score,
        confidence=confidence,
        affected_case_count=len(case_ids),
        affected_case_ids=case_ids,
        stage_ids=[
            stage_ids[name] for name in edge if name in stage_ids
        ],
        evidence_refs=_long_wait_evidence(edge, affected),
        limitations=[
            "No target time was provided, so this is a review signal rather than a confirmed service failure.",
            (
                f"Calculation: {sample_count} comparable connections; typical wait "
                f"{_format_duration(median)}; 90% waited no more than {_format_duration(p90)}; "
                f"review threshold {_format_duration(threshold)}."
            ),
            *(
                [f"{excluded_count} connections were excluded because their dates could not be compared."]
                if excluded_count
                else []
            ),
        ],
        comparison={
            "typical_case_count": typical_case_count,
            "typical_median_waiting_seconds": typical_median_waiting_seconds,
            "flagged_case_count": len(case_ids),
            "flagged_median_waiting_seconds": float(
                pd.Series([item["waiting_seconds"] for item in affected]).median()
            ),
            "review_threshold_seconds": threshold,
            "sample_count": sample_count,
            "p90_waiting_seconds": p90,
            "excluded_count": excluded_count,
            "trend": trend,
            "typical_top_route": list(_representative_variant(typical_work)) if not typical_work.empty else [],
            "flagged_top_route": list(_representative_variant(flagged_work)) if not flagged_work.empty else [],
            "segment_unavailable_reason": "No user-confirmed segment attribute is available for this process.",
        },
    )


def _with_outcome_findings(
    story: ProcessStory,
    work: pd.DataFrame,
    context: StoryBusinessContext,
) -> ProcessStory:
    new_findings = _outcome_findings(story, work, context)
    findings = _sort_findings([
        *story.findings,
        *_attach_segment_concentrations(new_findings, work),
    ])
    priority = _deterministic_priority(findings)
    terminal_summary = story.terminal_outcome_summary
    if terminal_summary is not None:
        terminal_summary = terminal_summary.model_copy(update={
            "inferred_completion_values": context.completion_activities,
            "completion_assumption": context.reasoning,
            "assumption_confidence": context.confidence,
            "assumption_requires_confirmation": bool(context.completion_activities),
        })
    return story.model_copy(update={
        "business_context": context,
        "terminal_outcome_summary": terminal_summary,
        "findings": findings,
        "priority_finding_id": priority.finding_id,
        "priority": priority,
    })


def _attach_segment_concentrations(
    findings: list[ProcessFinding],
    work: pd.DataFrame,
) -> list[ProcessFinding]:
    return [
        _with_segment_concentration(finding, work)
        for finding in findings
    ]


def _with_segment_concentration(
    finding: ProcessFinding,
    work: pd.DataFrame,
) -> ProcessFinding:
    affected = set(finding.affected_case_ids)
    all_cases = set(work["case_id"].astype(str))
    if len(affected) < MIN_SEGMENT_AFFECTED or len(all_cases) < MIN_SEGMENT_CASES:
        return finding

    excluded = {
        "case_id", "activity", "timestamp", "source_file", "source_log_id",
        "source_row_number", "source_column", "relationship_status",
        "transformation_type",
    }
    candidates = []
    # ponytail: one categorical attribute at a time; add bucketing or interaction
    # analysis only when real data shows this misses useful concentrations.
    for column in work.columns:
        if str(column).casefold() in excluded:
            continue
        values = work[["case_id", column]].dropna().copy()
        if values.empty:
            continue
        values["case_id"] = values["case_id"].astype(str)
        values["__value__"] = values[column].astype(str).str.strip()
        values = values[values["__value__"].ne("")].drop_duplicates(["case_id", "__value__"])
        value_count = values["__value__"].nunique()
        if value_count < 2 or value_count > min(MAX_SEGMENT_VALUES, max(2, len(all_cases) // 2)):
            continue
        known_cases = set(values["case_id"])
        known_affected = affected & known_cases
        if not known_affected:
            continue
        baseline_rate = len(known_affected) / len(known_cases)
        for value, rows in values.groupby("__value__", sort=True):
            segment_cases = set(rows["case_id"])
            segment_affected = affected & segment_cases
            if len(segment_cases) < MIN_SEGMENT_CASES or len(segment_affected) < MIN_SEGMENT_AFFECTED:
                continue
            affected_rate = len(segment_affected) / len(segment_cases)
            lift = affected_rate / baseline_rate
            if lift < MIN_SEGMENT_LIFT:
                continue
            candidates.append({
                "score": len(segment_affected) / len(affected) * min(lift, 3),
                "attribute": str(column),
                "value": str(value),
                "affected_case_ids": sorted(segment_affected),
                "segment_case_count": len(segment_cases),
                "affected_rate": affected_rate,
                "baseline_rate": baseline_rate,
                "lift": lift,
                "known_case_count": len(known_cases),
                "missing_case_count": len(all_cases - known_cases),
            })
    if not candidates:
        return finding

    best = sorted(
        candidates,
        key=lambda item: (-item["score"], -len(item["affected_case_ids"]), item["attribute"], item["value"]),
    )[0]
    evidence_id = "segment-" + sha256(
        f"{finding.finding_id}|{best['attribute']}|{best['value']}".encode()
    ).hexdigest()[:12]
    label = (
        f"{best['attribute']}: {best['value']}. "
        f"{len(best['affected_case_ids'])} of {best['segment_case_count']} affected "
        f"({best['affected_rate']:.1%} vs {best['baseline_rate']:.1%} overall)."
    )
    segment = SegmentConcentration(
        **{key: value for key, value in best.items() if key != "score"},
        affected_case_count=len(best["affected_case_ids"]),
        evidence_id=evidence_id,
    )
    comparison = finding.comparison.model_copy(
        update={"segment_unavailable_reason": None}
    ) if finding.comparison else None
    return finding.model_copy(update={
        "segment_concentration": segment,
        "comparison": comparison,
        "evidence_refs": [
            *finding.evidence_refs,
            EvidenceRef(
                evidence_id=evidence_id,
                source_type="event_log",
                label=label,
                value=best["value"],
            ),
        ],
        "limitations": [
            *finding.limitations,
            "Attribute concentration is an association, not proof that the value caused the issue.",
        ],
    })


def _deterministic_priority(findings: list[ProcessFinding]) -> StoryPriority:
    fingerprint = sha256(
        json.dumps(
            [
                {
                    "finding_id": finding.finding_id,
                    "rank_score": finding.rank_score,
                    "evidence_refs": [reference.evidence_id for reference in finding.evidence_refs],
                }
                for finding in findings
            ],
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    return StoryPriority(
        finding_id=findings[0].finding_id if findings else None,
        reason=(
            "This signal ranks highest using affected items, magnitude, and evidence confidence."
            if findings
            else None
        ),
        alternative_finding_ids=[finding.finding_id for finding in findings[1:]],
        candidate_set_fingerprint=fingerprint,
    )


def _long_wait_confidence(
    sample_count: int,
    excluded_count: int,
    affected: list[dict],
) -> ConfidenceAssessment:
    score = 1.0
    reasons = ["Confirmed Journey mappings and direct transition timestamps were used."]
    if excluded_count / (sample_count + excluded_count) > 0.10:
        score -= 0.20
        reasons.append("More than 10% of relevant transition timestamps were excluded.")
    if sample_count < 10:
        score -= 0.15
        reasons.append("Fewer than ten valid transition observations are available.")
    provenance_columns = {"source_log_id", "source_file", "source_row_number"}
    if any(
        not provenance_columns.issubset(item["target_row"])
        or any(pd.isna(item["target_row"].get(column)) for column in provenance_columns)
        for item in affected
    ):
        score -= 0.10
        reasons.append("Some source-row provenance is unavailable.")
    score = max(0.0, score)
    level = "high" if score >= 0.80 else "medium" if score >= 0.55 else "low"
    return ConfidenceAssessment(level=level, score=score, reasons=reasons)


def _long_wait_evidence(
    edge: tuple[str, str], affected: list[dict]
) -> list[EvidenceRef]:
    source, target = edge
    refs = []
    for index, item in enumerate(
        sorted(affected, key=lambda value: (value["case_id"], -value["waiting_seconds"]))[
            :MAX_EVIDENCE_REFS
        ],
        start=1,
    ):
        row = item["target_row"]
        refs.append(
            EvidenceRef(
                evidence_id=f"long-wait-event-{index}",
                source_type="event_log",
                label=f"{source} -> {target} wait for {item['case_id']}",
                source_log_id=_optional_string(row.get("source_log_id")),
                case_id=item["case_id"],
                source_filename=_optional_string(row.get("source_file")),
                source_row_number=_optional_int(row.get("source_row_number")),
                event_index=_optional_int(row.get("_source_order")),
                value=round(item["waiting_seconds"], 6),
            )
        )
    return refs


def _sort_findings(findings: list[ProcessFinding]) -> list[ProcessFinding]:
    return sorted(
        findings,
        key=lambda finding: (
            -finding.rank_score,
            -finding.affected_case_count,
            finding.finding_type,
            finding.finding_id,
        ),
    )


def _add_rework_pattern(
    patterns: dict[tuple[str, ...], dict],
    pattern: tuple[str, ...],
    case_id: str,
    occurrences: int,
) -> None:
    value = patterns.setdefault(pattern, {"case_ids": set(), "occurrences": 0})
    value["case_ids"].add(case_id)
    value["occurrences"] += occurrences


def _rework_finding(
    pattern: tuple[str, ...],
    value: dict,
    work: pd.DataFrame,
    stage_ids: dict[str, str],
    total_case_count: int,
) -> ProcessFinding:
    pattern_type, activity, *via = pattern
    case_ids = sorted(value["case_ids"])
    occurrence_count = int(value["occurrences"])
    affected_case_count = len(case_ids)
    extra_event_share = occurrence_count / len(work)
    confidence = _rework_confidence(occurrence_count, work, case_ids)
    rank_score = round(
        RANK_IMPACT_WEIGHT * affected_case_count / total_case_count
        + RANK_MAGNITUDE_WEIGHT
        * min(extra_event_share / REWORK_MAGNITUDE_SATURATION, 1)
        + RANK_CONFIDENCE_WEIGHT * confidence.score,
        6,
    )
    activity_names = [activity, *via]
    stage_id_list = [stage_ids[name] for name in activity_names if name in stage_ids]
    evidence_refs = _rework_evidence(pattern, work, case_ids)
    if pattern_type == "repeated":
        title = f"Review repeated {activity}"
        title_de = f"Wiederholung von {activity} prüfen"
        observed_fact = (
            f"{affected_case_count} items ({affected_case_count / total_case_count:.1%}) "
            f"repeated {activity}, adding {occurrence_count} extra recorded steps."
        )
        observed_fact_de = (
            f"{affected_case_count} Vorgänge ({affected_case_count / total_case_count:.1%}) "
            f"wiederholten {activity} und erzeugten {occurrence_count} zusätzliche aufgezeichnete Schritte."
        )
    else:
        middle = via[0]
        title = f"Review returns from {middle} to {activity}"
        title_de = f"Rückkehr von {middle} zu {activity} prüfen"
        observed_fact = (
            f"{affected_case_count} items ({affected_case_count / total_case_count:.1%}) followed "
            f"{activity} -> {middle} -> {activity} {occurrence_count} times."
        )
        observed_fact_de = (
            f"{affected_case_count} Vorgänge ({affected_case_count / total_case_count:.1%}) durchliefen "
            f"{activity} → {middle} → {activity} insgesamt {occurrence_count}-mal."
        )
    return ProcessFinding(
        finding_id=f"rework-{sha256('|'.join(pattern).encode()).hexdigest()[:12]}",
        finding_type="rework",
        title=title,
        title_de=title_de,
        observed_fact=observed_fact,
        observed_fact_de=observed_fact_de,
        severity=_severity(rank_score),
        rank_score=rank_score,
        confidence=confidence,
        affected_case_count=affected_case_count,
        affected_case_ids=case_ids,
        stage_ids=list(dict.fromkeys(stage_id_list)),
        evidence_refs=evidence_refs,
        limitations=["Repeated steps may be expected; review the affected items before treating them as rework."],
    )


def _format_duration(seconds: float) -> str:
    if seconds >= 86_400:
        return f"{seconds / 86_400:.1f} days"
    if seconds >= 3_600:
        return f"{seconds / 3_600:.1f} hours"
    if seconds >= 60:
        return f"{seconds / 60:.1f} minutes"
    return f"{seconds:.0f} seconds"


def _format_duration_de(seconds: float) -> str:
    if seconds >= 86_400:
        return f"{seconds / 86_400:.1f} Tage"
    if seconds >= 3_600:
        return f"{seconds / 3_600:.1f} Stunden"
    if seconds >= 60:
        return f"{seconds / 60:.1f} Minuten"
    return f"{seconds:.0f} Sekunden"


def _rework_confidence(
    occurrence_count: int,
    work: pd.DataFrame,
    case_ids: list[str],
) -> ConfidenceAssessment:
    score = 1.0
    reasons = ["Confirmed Journey mappings and repeated event sequences were used."]
    if occurrence_count < 10:
        score -= 0.15
        reasons.append("Fewer than ten repeated-event observations are available.")
    provenance_columns = {"source_log_id", "source_file", "source_row_number"}
    relevant = work[work["case_id"].isin(case_ids)]
    if not provenance_columns.issubset(work.columns) or relevant[list(provenance_columns)].isna().any().any():
        score -= 0.10
        reasons.append("Some source-row provenance is unavailable.")
    score = max(0.0, score)
    level = "high" if score >= 0.80 else "medium" if score >= 0.55 else "low"
    return ConfidenceAssessment(level=level, score=score, reasons=reasons)


def _rework_evidence(
    pattern: tuple[str, ...],
    work: pd.DataFrame,
    case_ids: list[str],
) -> list[EvidenceRef]:
    pattern_type, activity, *via = pattern
    evidence_rows = []
    for case_id, events in ordered_events(work[work["case_id"].isin(case_ids)]).groupby("case_id", sort=False):
        activities = events["activity"].tolist()
        if pattern_type == "repeated":
            positions = [index for index, name in enumerate(activities) if name == activity][1:]
        else:
            positions = [
                index + 2
                for index, values in enumerate(zip(activities, activities[1:], activities[2:]))
                if values == (activity, via[0], activity)
            ]
        for position in positions:
            evidence_rows.append((str(case_id), position, events.iloc[position]))

    refs = []
    for ref_index, (case_id, _, row) in enumerate(
        sorted(evidence_rows, key=lambda item: (item[0], item[1]))[:MAX_EVIDENCE_REFS],
        start=1,
    ):
        refs.append(
            EvidenceRef(
                evidence_id=f"rework-event-{ref_index}",
                source_type="event_log",
                label=f"{row['activity']} repeated for {case_id}",
                source_log_id=_optional_string(row.get("source_log_id")),
                case_id=case_id,
                source_filename=_optional_string(row.get("source_file")),
                source_row_number=_optional_int(row.get("source_row_number")),
                event_index=_optional_int(row.get("_source_order")),
                value=str(row["activity"]),
            )
        )
    return refs


def _severity(rank_score: float) -> str:
    if rank_score >= 0.70:
        return "urgent"
    if rank_score >= 0.35:
        return "important"
    return "notice"


def _optional_string(value) -> str | None:
    return str(value) if pd.notna(value) else None


def _optional_int(value) -> int | None:
    try:
        return int(value) if pd.notna(value) else None
    except (TypeError, ValueError):
        return None


def _provenance(journey, content_hash: str) -> StoryProvenance:
    return StoryProvenance(
        generated_log_content_hash=content_hash,
        confirmed_steps_fingerprint=_fingerprint(journey.confirmed_steps),
        confirmed_relationships_fingerprint=_fingerprint(
            journey.confirmed_relationships or [journey.confirmed_relationship]
        ),
        finding_algorithm_version=FINDING_ALGORITHM_VERSION,
        stage_grouping_version=STAGE_GROUPING_VERSION,
    )


def _fingerprint(value: object) -> str:
    serialized = json.dumps(value, default=lambda item: item.model_dump(mode="json"), sort_keys=True)
    return sha256(serialized.encode("utf-8")).hexdigest()


def _timestamp_iso(value) -> str | None:
    return value.isoformat() if pd.notna(value) else None
