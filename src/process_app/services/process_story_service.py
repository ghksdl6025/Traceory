"""Deterministic Process Story projection for built Journeys."""

from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from types import SimpleNamespace
from typing import Literal

import pandas as pd
from openai import OpenAI, OpenAIError
from pydantic import BaseModel, Field

from process_app.schemas.api_process_story import (
    ConfidenceAssessment,
    EvidenceRef,
    InferenceAlternative,
    Limitation,
    ProcessFinding,
    ProcessPerspective,
    ProcessScope,
    ProcessStage,
    ProcessStory,
    ProcessTransition,
    SegmentConcentration,
    StoryBusinessContext,
    StoryInference,
    StoryPriority,
    StoryProvenance,
    StorySolutionOption,
    TerminalOutcomeSummary,
    TerminalOutcomeValue,
)
from process_app.schemas.api_journeys import (
    FindingMeasure,
    FindingRemeasureResponse,
    FindingReviewRecord,
)
from process_app.services.analysis_cache import AnalysisCache
from process_app.services.app_settings_service import AppSettingsService
from process_app.services.journey_service import JourneyService
from process_app.services.log_profile_service import LogProfileService, _detect_mapping
from process_app.services.log_service import LogService
from tools.event_log_tools import detect_rework_loops_core
from tools.process_mining_core import discover_dfg, ordered_events, variant_counts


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
AI_PRIORITY_PROMPT_VERSION = "story-priority-v23"
BUSINESS_CONTEXT_PROMPT_VERSION = "business-context-v1"


class ProcessStoryError(ValueError):
    """Expected Process Story API failure with a stable error code."""

    def __init__(self, status_code: int, error_code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code


class _AIInference(BaseModel):
    hypothesis: str = Field(min_length=1, max_length=500)
    confidence: Literal["low", "medium", "high"]
    supporting_evidence_refs: list[str] = Field(min_length=1)
    counterevidence_refs: list[str] = Field(default_factory=list)
    alternatives: list[InferenceAlternative] = Field(default_factory=list, max_length=2)
    solution_options: list[StorySolutionOption] = Field(default_factory=list, max_length=2)
    next_check: str = Field(min_length=1, max_length=500)
    limitations: list[str] = Field(default_factory=list)


class _AISolutionVerification(BaseModel):
    supported_solution_indexes: list[int] = Field(default_factory=list)


class _AIBusinessContext(BaseModel):
    business_entity: str = Field(min_length=1, max_length=80)
    completion_activities: list[str] = Field(default_factory=list)
    negative_outcome_activities: list[str] = Field(default_factory=list)
    confidence: Literal["low", "medium", "high"]
    reasoning: str = Field(min_length=1, max_length=500)


class _AILeadSelection(BaseModel):
    selected_finding_id: str
    why_this_was_prioritized: str = Field(min_length=1, max_length=240)
    alternative_finding_ids: list[str] = Field(default_factory=list)
    cited_evidence_refs: list[str] = Field(min_length=1)
    inference: _AIInference | None = None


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
        if cached is not None:
            return self._prioritize(log, cached, language, journey.finding_reviews) if include_ai_priority else cached

        try:
            frame = self.logs.read_frame(log)
            story = _compose_story(journey, frame, provenance)
        except (OSError, ValueError, KeyError) as error:
            raise ProcessStoryError(
                422,
                "confirmed_mapping_required",
                f"The confirmed Journey mapping cannot produce a process story: {error}",
            ) from error
        story = self.cache.set(log, "process_story", parameters, story)
        return self._prioritize(log, story, language, journey.finding_reviews) if include_ai_priority else story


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
        mapping = log.column_mapping or _detect_mapping(list(frame.columns))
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
        cached = self.cache.get(log, "process_story", parameters, ProcessStory)
        review_journey = self.journeys.get_by_generated_log(log_id)
        reviews = review_journey.finding_reviews if review_journey else {}
        if cached is not None:
            return self._prioritize(log, cached, language, reviews) if include_ai_priority else cached
        try:
            story = _compose_story(source, normalized, provenance, confirmed_by_user=bool(log.column_mapping))
        except (OSError, ValueError, KeyError) as error:
            raise ProcessStoryError(
                422,
                "invalid_event_log",
                f"The mapped event log cannot produce a process story: {error}",
            ) from error
        if validation_issues:
            warning_reasons = [issue.observed or issue.message for issue in validation_issues]
            story = story.model_copy(update={
                "lifecycle_status": "degraded",
                "confidence": story.confidence.model_copy(update={
                    "level": "medium" if story.confidence.level == "high" else story.confidence.level,
                    "score": min(story.confidence.score, 0.75),
                    "reasons": story.confidence.reasons + warning_reasons,
                }),
                "limitations": story.limitations + [
                    Limitation(code=f"source_{issue.code}", message=issue.observed or issue.message)
                    for issue in validation_issues
                ],
            })
        story = self.cache.set(log, "process_story", parameters, story)
        return self._prioritize(log, story, language, reviews) if include_ai_priority else story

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
            return story.model_copy(update={"priority": priority})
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


def _terminal_outcome_summary(
    work: pd.DataFrame,
    total_case_count: int,
) -> TerminalOutcomeSummary:
    terminal_rows = ordered_events(work).groupby("case_id", sort=False).tail(1).copy()
    terminal_rows["case_id"] = terminal_rows["case_id"].astype(str)
    terminal_rows["_normalized_outcome"] = terminal_rows["activity"].astype(str).str.strip().str.casefold()
    values = []
    for _, rows in terminal_rows.groupby("_normalized_outcome", sort=False):
        rows = rows.sort_values(["case_id", "timestamp"], kind="stable")
        label = str(rows.iloc[0]["activity"]).strip()
        case_ids = sorted(set(rows["case_id"]))
        values.append(TerminalOutcomeValue(
            value=label,
            count=len(case_ids),
            rate=len(case_ids) / total_case_count if total_case_count else 0,
            affected_item_ids=case_ids,
            source_evidence_refs=_terminal_evidence_refs(rows, "terminal-outcome"),
        ))
    return TerminalOutcomeSummary(values=sorted(values, key=lambda item: (-item.count, item.value.casefold())))


def _outcome_findings(
    story: ProcessStory,
    work: pd.DataFrame,
    context: StoryBusinessContext,
) -> list[ProcessFinding]:
    dated = work.dropna(subset=["timestamp"]).copy()
    if dated.empty:
        return []
    terminal_rows = ordered_events(dated).groupby("case_id", sort=False).tail(1)
    terminal_rows["case_id"] = terminal_rows["case_id"].astype(str)
    completion = set(context.completion_activities)
    negative = set(context.negative_outcome_activities)
    findings = []
    if negative:
        negative_rows = terminal_rows[terminal_rows["activity"].isin(negative)]
        if not negative_rows.empty:
            findings.append(_terminal_finding(
                story,
                negative_rows,
                context,
                finding_type="negative_outcome",
                title=f"Check negative outcomes: {', '.join(sorted(negative))}",
                title_de=f"Negative Ergebnisse prüfen: {', '.join(sorted(negative))}",
                limitation="Outcome meaning was inferred from the activity labels and may need business context.",
            ))
    if completion:
        unresolved_rows = terminal_rows[~terminal_rows["activity"].isin(completion | negative)]
        if not unresolved_rows.empty:
            findings.append(_terminal_finding(
                story,
                unresolved_rows,
                context,
                finding_type="unresolved",
                title="Check items unresolved at the end of this data",
                title_de="Am Datenende ungelöste Vorgänge prüfen",
                limitation="These items may include work that was still legitimately in progress when the data ended.",
            ))
    return findings


def _terminal_finding(
    story: ProcessStory,
    rows: pd.DataFrame,
    context: StoryBusinessContext,
    *,
    finding_type: Literal["negative_outcome", "unresolved"],
    title: str,
    title_de: str,
    limitation: str,
) -> ProcessFinding:
    case_ids = sorted(set(rows["case_id"].astype(str)))
    activities = sorted(set(rows["activity"].astype(str)))
    confidence_score = {"low": 0.5, "medium": 0.7, "high": 0.9}[context.confidence]
    affected_share = len(case_ids) / story.scope.case_count if story.scope.case_count else 0
    rank_score = round(0.8 * affected_share + 0.2 * confidence_score, 6)
    evidence_refs = _terminal_evidence_refs(rows, finding_type)
    return ProcessFinding(
        finding_id=f"{finding_type}-{sha256('|'.join(activities).encode()).hexdigest()[:12]}",
        finding_type=finding_type,
        title=title,
        title_de=title_de,
        observed_fact=(
            f"{len(case_ids)} items ({affected_share:.1%}) ended at "
            f"{', '.join(activities)} in the uploaded data."
        ),
        observed_fact_de=(
            f"{len(case_ids)} Vorgänge ({affected_share:.1%}) endeten in den hochgeladenen Daten bei "
            f"{', '.join(activities)}."
        ),
        severity=_severity(rank_score),
        rank_score=rank_score,
        confidence=ConfidenceAssessment(
            level=context.confidence,
            score=confidence_score,
            reasons=[context.reasoning],
        ),
        affected_case_count=len(case_ids),
        affected_case_ids=case_ids,
        stage_ids=[stage.stage_id for stage in story.stages if stage.label in activities],
        evidence_refs=evidence_refs,
        limitations=[
            limitation,
            "This observation describes the final recorded event; it does not establish a cause.",
        ],
    )


def _terminal_evidence_refs(rows: pd.DataFrame, evidence_prefix: str) -> list[EvidenceRef]:
    references = []
    for _, row in rows.sort_values(["case_id", "timestamp"], kind="stable").head(MAX_EVIDENCE_REFS).iterrows():
        case_id = str(row["case_id"])
        activity = str(row["activity"])
        evidence_hash = sha256(f"{case_id}|{activity}".encode()).hexdigest()[:10]
        references.append(EvidenceRef(
            evidence_id=f"{evidence_prefix}-event-{evidence_hash}",
            source_type="event_log",
            label=f"{case_id} ended at {activity}",
            source_log_id=_optional_string(row.get("source_log_id")),
            case_id=case_id,
            source_filename=_optional_string(row.get("source_file")),
            source_row_number=_optional_int(row.get("source_row_number")),
            event_index=_optional_int(row.get("_source_order")),
            value=activity,
        ))
    return references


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


def _priority_prompt(
    story: ProcessStory,
    language: str,
    feedback: list[dict[str, str | None]] | None = None,
) -> str:
    candidates = [
        {
            "finding_id": finding.finding_id,
            "finding_type": finding.finding_type,
            "observed_fact": finding.observed_fact,
            "rank_score": finding.rank_score,
            "affected_case_count": finding.affected_case_count,
            "affected_share": round(
                finding.affected_case_count / story.scope.case_count,
                6,
            ) if story.scope.case_count else 0,
            "confidence": finding.confidence.model_dump(mode="json"),
            "comparison": (
                finding.comparison.model_dump(mode="json") if finding.comparison else None
            ),
            "segment_concentration": (
                finding.segment_concentration.model_dump(mode="json")
                if finding.segment_concentration else None
            ),
            "limitations": finding.limitations,
            "evidence_refs": [
                reference.evidence_id for reference in finding.evidence_refs
            ],
        }
        for finding in story.findings
    ]
    language_style = (
        "Say Rückerstattung instead of Refund, avoid Prozess when Bestellungen or Vorgänge is clearer, and use normal "
        "German sentence order. Write mechanisms and first steps as direct actions, for example 'Notieren Sie den Grund "
        "jeder Rückerstattung.' Never use noun fragments such as 'Einfaches Überwachen' or 'Prüfung der Zahlungswege'. "
        "The hypothesis must follow the natural shape 'Bei ... gibt es häufiger ...; die Ursache ist unklar.' Never write "
        "'führt zu Refunds'. Use simple infinitive titles such as 'Gründe für Rückerstattungen notieren', never hyphenated titles. "
        if language == "German"
        else "Use natural English throughout. Do not include words or examples from another language. Name the actual "
        "business outcome and supported segment in the hypothesis. Never say 'negative outcome pattern', 'lead', or "
        "'order process' when the supplied evidence names the outcome more clearly. "
    )
    return (
        "Choose one lead issue only from the supplied deterministic candidates. "
        "Do not calculate or invent a number, finding, case, SLA, observation, or evidence. "
        "Also provide an evidence-grounded business hypothesis as inference, clearly using uncertain "
        "language, with confidence, supporting_evidence_refs, counterevidence_refs, no more than two "
        "alternatives (each with hypothesis and supporting_evidence_refs), next_check, and limitations. "
        "When evidence supports a practical response, include one or two solution_options. Each must "
        "include title, mechanism, supporting_evidence_refs, effort, risk, tradeoff, reversible_first_step, "
        "success_measure, and up to three assumptions. Keep actions proposal-only and do not imply they were "
        "executed. Do not recommend blaming, disciplining, replacing, or removing a person or vendor from "
        "attribute concentration alone. A solution may use an unobserved mechanism only as an idea to test: "
        "name every missing fact in assumptions, keep the wording hypothetical, and make the first step gather "
        "evidence reversibly. Return no solution only when no safe test can be named. "
        "Previous user feedback may reject or correct an earlier interpretation. Treat it as user context, "
        "not as an observed event-log fact, and do not repeat a rejected interpretation without new support. "
        "Use exactly the requested keys. Put solution_options inside inference; never return potential_solutions. "
        "Use only low, medium, or high for confidence, effort, and risk. Evidence reference fields may contain "
        "only evidence_id values from a candidate, never finding_id values. alternative_finding_ids may contain "
        "only other supplied finding_id values. Include at least one credible alternative. Include a reversible "
        "solution option only when the supplied evidence supports it. Do not write digits in any explanatory text field. "
        "Use plain business language, no internal terms such as finding, candidate, rank score, "
        "Journey, mapping, bottleneck, or handoff. Write for a small-business owner with no analysis training. "
        "Use natural wording and word order in the requested language, not literal translation. Remove filler and "
        "obvious repeated subjects. Keep the hypothesis to one short sentence: state the business problem first, "
        "then say the cause is unknown when the supplied evidence does not prove it. "
        "Keep each solution title under eight words, its mechanism to one short sentence, and its first step to one "
        "short action. Use direct verbs and everyday words. Never expose raw column syntax such as "
        "'channel = Mobile'; write 'mobile orders' or another natural business phrase. "
        f"{language_style}"
        "Do not use high confidence for a cause inferred only from association or segment concentration. "
        "In hypothesis, name the observed business problem and any supported segment pattern, then say when the cause is unknown. "
        "Do not state an unobserved mechanism, remedy, system behavior, or operational change as fact; it may appear only "
        "as an assumption to test with a reversible first step. "
        "Keep the explanation under 180 characters, use no more than two "
        "short sentences, and cite evidence IDs from "
        "the selected candidate. Return JSON only with selected_finding_id, "
        "why_this_was_prioritized, alternative_finding_ids, cited_evidence_refs, and inference. "
        f"Write the explanation in {language}. Business context: "
        f"{json.dumps(story.business_context.model_dump(mode='json') if story.business_context else None, ensure_ascii=False)}. "
        f"Previous user feedback: {json.dumps(feedback or [], ensure_ascii=False)}. Candidates: "
        f"{json.dumps(candidates, ensure_ascii=False, sort_keys=True)}"
    )


def _solution_verification_prompt(
    story: ProcessStory,
    finding_id: str | None,
    inference: StoryInference,
) -> str:
    finding = next((item for item in story.findings if item.finding_id == finding_id), None)
    evidence = [
        {"evidence_id": item.evidence_id, "label": item.label}
        for item in (finding.evidence_refs if finding else [])
    ]
    return (
        "Act as a conservative final reviewer of proposed business actions. Return JSON only with "
        "supported_solution_indexes. Keep an option only when its cited evidence supports the observed "
        "problem, every required but unobserved fact or capability is explicitly named in assumptions, "
        "the first step tests or observes the idea reversibly, and the option does not assume authority "
        "to change people, vendors, systems, policies, prices, or customer communication. Reject an option "
        "that asserts an unobserved cause such as payment failure, staffing shortage, latency, demand, or "
        "system behavior without naming it as an assumption to test. Indexes are zero-based. Input: "
        f"{json.dumps({'hypothesis': inference.hypothesis, 'evidence': evidence, 'solutions': [item.model_dump(mode='json') for item in inference.solution_options]}, ensure_ascii=False)}"
    )


def _with_verified_solutions(
    inference: StoryInference,
    output_text: str,
) -> StoryInference:
    verification = _AISolutionVerification.model_validate(
        json.loads(_clean_ai_json(output_text))
    )
    indexes = set(verification.supported_solution_indexes)
    return inference.model_copy(update={
        "solution_options": [
            solution
            for index, solution in enumerate(inference.solution_options)
            if index in indexes
        ]
    })


def _inference_feedback(
    reviews: dict[str, FindingReviewRecord],
) -> list[dict[str, str | None]]:
    return [
        {
            "finding_id": finding_id,
            "verdict": review.verdict,
            "correction": review.correction,
        }
        for finding_id, review in reviews.items()
        if review.verdict is not None
    ]


def _business_context_prompt(
    story: ProcessStory,
    end_counts: dict[str, int],
    language: str,
) -> str:
    return (
        "Infer a plain-language business entity and the semantic role of terminal activities. "
        "Choose completion_activities and negative_outcome_activities only from the exact supplied "
        "activity labels. Leave either list empty when the labels do not support the inference. "
        "Do not invent an SLA, outcome, activity, or business fact. Return JSON only with "
        "business_entity, completion_activities, negative_outcome_activities, confidence, and reasoning. "
        "Set confidence to exactly low, medium, or high. Keep reasoning under 240 characters. "
        f"Write business_entity and reasoning in {language}. Input: "
        f"{json.dumps({'title': story.title, 'case_label': story.perspective.case_label, 'activities': [stage.label for stage in story.stages], 'terminal_activity_counts': end_counts}, ensure_ascii=False, sort_keys=True)}"
    )


def _validated_business_context(
    story: ProcessStory,
    output_text: str,
    model: str,
) -> StoryBusinessContext:
    context = _AIBusinessContext.model_validate(json.loads(_clean_ai_json(output_text)))
    activities = {stage.label for stage in story.stages}
    selected = {*context.completion_activities, *context.negative_outcome_activities}
    if selected - activities:
        raise ValueError("AI business context selected an activity outside the Story.")
    if set(context.completion_activities) & set(context.negative_outcome_activities):
        raise ValueError("An activity cannot be both completion and negative outcome.")
    return StoryBusinessContext(
        **context.model_dump(mode="json"),
        model=model,
        prompt_version=BUSINESS_CONTEXT_PROMPT_VERSION,
    )


def _validated_ai_priority(
    story: ProcessStory,
    output_text: str,
    model: str,
    language: str = "English",
) -> tuple[StoryPriority, StoryInference | None]:
    selection = _AILeadSelection.model_validate(json.loads(_normalize_ai_language(_clean_ai_json(output_text), language)))
    candidates = {finding.finding_id: finding for finding in story.findings}
    selected = candidates.get(selection.selected_finding_id)
    if selected is None:
        raise ValueError("AI selected a finding outside the candidate set.")
    alternatives = [
        identifier
        for identifier in dict.fromkeys(selection.alternative_finding_ids)
        if identifier in candidates and identifier != selection.selected_finding_id
    ]
    if len(candidates) > 1 and not alternatives:
        alternatives = [
            identifier for identifier in candidates if identifier != selection.selected_finding_id
        ][:1]
    selected_evidence = {reference.evidence_id for reference in selected.evidence_refs}
    if not set(selection.cited_evidence_refs).issubset(selected_evidence):
        raise ValueError("AI cited evidence outside the selected finding.")
    reason = selection.why_this_was_prioritized.strip()
    if len([part for part in re.split(r"[.!?]+", reason) if part.strip()]) > 2:
        raise ValueError("AI priority explanation exceeds two sentences.")
    evidence_text = _priority_prompt(story, "English")
    inference_text = json.dumps(
        selection.inference.model_dump(mode="json") if selection.inference else {},
        ensure_ascii=False,
    )
    if not _number_tokens(f"{reason} {inference_text}").issubset(_number_tokens(evidence_text)):
        raise ValueError("AI priority explanation introduced an unsupported number.")
    if re.search(r"\b(finding|candidate|rank.?score|journey|mapping)\b", reason, re.I):
        raise ValueError("AI priority explanation exposed internal terminology.")
    inference = None
    if selection.inference:
        known_evidence = {
            reference.evidence_id
            for finding in story.findings
            for reference in finding.evidence_refs
        }
        cited_inference = {
            *selection.inference.supporting_evidence_refs,
            *selection.inference.counterevidence_refs,
            *(
                reference
                for alternative in selection.inference.alternatives
                for reference in alternative.supporting_evidence_refs
            ),
            *(
                reference
                for solution in selection.inference.solution_options
                for reference in solution.supporting_evidence_refs
            ),
        }
        if cited_inference - known_evidence:
            raise ValueError("AI inference cited evidence outside the supplied Story.")
        inference_payload = selection.inference.model_dump(mode="json")
        inference_payload["hypothesis"] = _sanitize_hypothesis(inference_payload["hypothesis"], language)
        inference_payload["next_check"] = _localized_next_check(inference_payload["next_check"], language)
        inference_payload["confidence"] = (
            "low"
            if selected.confidence.level == "low" or selection.inference.confidence == "low"
            else "medium"
        )
        inference_payload["solution_options"] = [
            solution.model_dump(mode="json")
            for solution in selection.inference.solution_options
            if set(solution.supporting_evidence_refs).issubset(selected_evidence)
            and _solution_uses_direct_language(solution, language)
            and not re.search(
                r"\b(bottleneck|handoff|process[ -]?mining)\b",
                json.dumps(solution.model_dump(mode="json"), ensure_ascii=False),
                re.I,
            )
        ]
        inference = StoryInference.model_validate({
            **inference_payload,
            "model": model,
            "prompt_version": AI_PRIORITY_PROMPT_VERSION,
        })
    priority = StoryPriority(
        source="ai",
        status="ready",
        finding_id=selected.finding_id,
        reason=reason,
        alternative_finding_ids=alternatives,
        cited_evidence_refs=list(dict.fromkeys(selection.cited_evidence_refs)),
        candidate_set_fingerprint=story.priority.candidate_set_fingerprint,
        ai_model=model,
        ai_prompt_version=AI_PRIORITY_PROMPT_VERSION,
    )
    return priority, inference


def _clean_ai_json(output_text: str) -> str:
    cleaned = output_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.removeprefix("```json").removeprefix("```")
        cleaned = cleaned.removesuffix("```").strip()
    return cleaned


def _normalize_ai_language(output_text: str, language: str) -> str:
    if language != "German":
        return output_text
    output_text = re.sub(r"\b(?:Refounds|Refonds|Refunds|Refunde)\b", "Rückerstattungen", output_text, flags=re.I)
    return re.sub(r"\bBei Mobile Bestellungen\b", "Bei mobilen Bestellungen", output_text)


def _localized_next_check(value: str, language: str) -> str:
    if language == "German" and re.search(r"\b(?:review|findings?|after|data collection)\b", value, re.I):
        return "Prüfen Sie die betroffenen Vorgänge nach dem ersten Test erneut."
    if language == "German" and value.strip().casefold() == "nach der ersten datenerhebung":
        return "Prüfen Sie die Ergebnisse nach der ersten Datenerhebung."
    return value


def _sanitize_hypothesis(value: str, language: str) -> str:
    if language == "German":
        return re.sub(
            r"\s+(?:wegen|aufgrund|durch)\b.*?(?:[,;]?\s*die Ursache ist unklar\.?$)",
            "; die Ursache ist unklar.",
            value,
            flags=re.I,
        )
    return re.sub(
        r"\s+(?:due to|because of|caused by)\b.*?(?:[,;]?\s*(?:the )?cause is unknown\.?$)",
        "; the cause is unknown.",
        value,
        flags=re.I,
    )


def _solution_uses_direct_language(solution: StorySolutionOption, language: str) -> bool:
    if language != "German":
        return True
    title = getattr(solution, "title", "").strip()
    first_step = solution.reversible_first_step.strip()
    return not re.match(r"^(?:Notiere|Prüfe|Teste|Überwache)\b", title, re.I) and not re.match(
        r"^(?:Durchführung|Prüfung|Analyse|Überwachung|Beginnen Sie mit .+ zu )\b",
        first_step,
        re.I,
    )


def _number_tokens(value: str) -> set[str]:
    return set(re.findall(r"(?<![\w-])\d+(?:[.,]\d+)?%?", value))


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


def _representative_variant(work: pd.DataFrame) -> tuple[str, ...]:
    variants = variant_counts(work)
    return min(variants, key=lambda variant: (-variants[variant], variant))


def _activity_order(
    journey,
    work: pd.DataFrame,
    primary_variant: tuple[str, ...],
) -> list[str]:
    observed = ordered_events(work).copy()
    observed["_position"] = observed.groupby("case_id", sort=False).cumcount()
    median_positions = observed.groupby("activity", sort=False)["_position"].median()
    confirmed = {
        step.activity_name: index
        for index, step in enumerate(journey.confirmed_steps)
        if step.included
    }
    primary_activities = list(dict.fromkeys(primary_variant))
    remaining = sorted(
        set(observed["activity"].astype(str).unique()) - set(primary_activities),
        key=lambda activity: (
            median_positions.get(activity, float("inf")),
            confirmed.get(activity, len(confirmed)),
            activity,
        ),
    )
    return primary_activities + remaining


def _stages(activity_order: list[str], work: pd.DataFrame, timed: pd.DataFrame) -> list[ProcessStage]:
    starts: set[str] = set()
    ends: set[str] = set()
    if not timed.empty:
        _, _, start_counts, end_counts = discover_dfg(timed)
        starts, ends = set(start_counts), set(end_counts)
    summary = work.groupby("activity", sort=False).agg(
        case_count=("case_id", "nunique"),
        event_count=("case_id", "size"),
    )
    stages = []
    for position, activity in enumerate(dict.fromkeys(activity_order), start=1):
        if activity not in summary.index:
            continue
        values = summary.loc[activity]
        stages.append(
            ProcessStage(
                stage_id=f"stage-{position}",
                label=activity,
                activity_names=[activity],
                position=position,
                case_count=int(values["case_count"]),
                event_count=int(values["event_count"]),
                is_start=activity in starts,
                is_end=activity in ends,
                grouping_source="deterministic",
            )
        )
    return stages


def _transitions(activity_order: list[str], timed: pd.DataFrame) -> list[ProcessTransition]:
    if timed.empty:
        return []
    stage_ids = {activity: f"stage-{index}" for index, activity in enumerate(dict.fromkeys(activity_order), start=1)}
    frequency, performance, _, _ = discover_dfg(timed)
    ordered = ordered_events(timed)
    grouped = ordered.groupby("case_id", sort=False)
    edge_rows = pd.DataFrame(
        {
            "case_id": ordered["case_id"].astype(str),
            "source": ordered["activity"].astype(str),
            "target": grouped["activity"].shift(-1),
        }
    ).dropna(subset=["target"])
    case_counts = edge_rows.groupby(["source", "target"], sort=False)["case_id"].nunique()

    transitions = []
    for (source, target), count in sorted(frequency.items()):
        if source not in stage_ids or target not in stage_ids:
            continue
        transitions.append(
            ProcessTransition(
                transition_id=f"{stage_ids[source]}-to-{stage_ids[target]}",
                source_stage_id=stage_ids[source],
                target_stage_id=stage_ids[target],
                case_count=int(case_counts.get((source, target), 0)),
                event_count=count,
                median_waiting_seconds=performance[(source, target)]["median"],
            )
        )
    return transitions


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
