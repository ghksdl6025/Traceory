"""Deterministic Process Story projection for built Journeys."""

from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from types import SimpleNamespace

import pandas as pd
from openai import OpenAI, OpenAIError
from pydantic import BaseModel, Field

from process_app.schemas.api_process_story import (
    ConfidenceAssessment,
    EvidenceRef,
    Limitation,
    ProcessFinding,
    ProcessPerspective,
    ProcessScope,
    ProcessStage,
    ProcessStory,
    ProcessTransition,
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
from process_app.services.log_profile_service import LogProfileService, _detect_mapping
from process_app.services.log_service import LogService
from tools.event_log_tools import detect_rework_loops_core
from tools.process_mining_core import discover_dfg, ordered_events, variant_counts


STAGE_GROUPING_VERSION = "1.2"
FINDING_ALGORITHM_VERSION = "rework-long-wait-v8"
RANK_IMPACT_WEIGHT = 0.50
RANK_MAGNITUDE_WEIGHT = 0.30
RANK_CONFIDENCE_WEIGHT = 0.20
REWORK_MAGNITUDE_SATURATION = 0.25
LONG_WAIT_MIN_SAMPLES = 5
LONG_WAIT_IQR_MULTIPLIER = 1.5
LONG_WAIT_MEDIAN_MULTIPLIER = 2
LONG_WAIT_MAGNITUDE_SATURATION = 3
MAX_EVIDENCE_REFS = 5
AI_PRIORITY_PROMPT_VERSION = "story-priority-v2"


class ProcessStoryError(ValueError):
    """Expected Process Story API failure with a stable error code."""

    def __init__(self, status_code: int, error_code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code


class _AILeadSelection(BaseModel):
    selected_finding_id: str
    why_this_was_prioritized: str = Field(min_length=1, max_length=240)
    alternative_finding_ids: list[str] = Field(default_factory=list)
    cited_evidence_refs: list[str] = Field(min_length=1)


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
            return self._prioritize(log, cached, language) if include_ai_priority else cached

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
        return self._prioritize(log, story, language) if include_ai_priority else story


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

        normalized = pd.DataFrame(
            {
                "case_id": frame[mapping.case_id_column],
                "activity": frame[mapping.activity_column],
                "timestamp": frame[mapping.timestamp_column],
                "source_log_id": log.log_id,
                "source_file": log.original_filename,
                "source_row_number": range(log.source_row_offset, log.source_row_offset + len(frame)),
            }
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
        if cached is not None:
            return self._prioritize(log, cached, language) if include_ai_priority else cached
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
        return self._prioritize(log, story, language) if include_ai_priority else story

    def _prioritize(self, log, story: ProcessStory, language: str) -> ProcessStory:
        if not story.findings:
            return story
        language = "German" if language == "German" else "English"
        provider = self.settings.get_ai_provider() if hasattr(self.settings, "get_ai_provider") else "openai"
        api_key = self.settings.get_openai_api_key()
        if provider == "none" or (provider == "openai" and not api_key):
            return story
        model = self.settings.get_ai_model() if hasattr(self.settings, "get_ai_model") else self.settings.get_openai_model()
        parameters = {
            "candidate_set_fingerprint": story.priority.candidate_set_fingerprint,
            "provider": provider,
            "model": model,
            "prompt_version": AI_PRIORITY_PROMPT_VERSION,
            "language": language,
        }
        cached = self.cache.get(log, "process_story_priority", parameters, StoryPriority)
        if cached is not None:
            return story.model_copy(
                update={"priority_finding_id": cached.finding_id, "priority": cached}
            )
        try:
            prompt = _priority_prompt(story, language)
            if self.ai_client is not None:
                output_text = getattr(self.ai_client.responses.create(model=model, input=prompt), "output_text", "")
            elif hasattr(self.settings, "generate_text"):
                output_text = self.settings.generate_text(prompt, timeout=10.0)
            else:
                output_text = getattr(
                    OpenAI(api_key=api_key, timeout=10.0, max_retries=0).responses.create(model=model, input=prompt),
                    "output_text",
                    "",
                )
            priority = _validated_ai_priority(
                story,
                output_text,
                model,
            )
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
        self.cache.set(log, "process_story_priority", parameters, priority)
        return story.model_copy(
            update={"priority_finding_id": priority.finding_id, "priority": priority}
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
    findings = _sort_findings(
        _rework_findings(work, stages, scope.case_count) + long_wait_findings
    )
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


def _priority_prompt(story: ProcessStory, language: str) -> str:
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
            "limitations": finding.limitations,
            "evidence_refs": [
                reference.evidence_id for reference in finding.evidence_refs
            ],
        }
        for finding in story.findings
    ]
    return (
        "Choose one lead issue only from the supplied deterministic candidates. "
        "Do not calculate or invent a number, finding, case, SLA, cause, or business impact. "
        "Use plain business language, no internal terms such as finding, candidate, rank score, "
        "Journey, or mapping. Keep the explanation under 180 characters, use no more than two "
        "short sentences, and cite evidence IDs from "
        "the selected candidate. Return JSON only with selected_finding_id, "
        "why_this_was_prioritized, alternative_finding_ids, and cited_evidence_refs. "
        f"Write the explanation in {language}. Candidates: "
        f"{json.dumps(candidates, ensure_ascii=False, sort_keys=True)}"
    )


def _validated_ai_priority(
    story: ProcessStory,
    output_text: str,
    model: str,
) -> StoryPriority:
    cleaned = output_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.removeprefix("```json").removeprefix("```")
        cleaned = cleaned.removesuffix("```").strip()
    selection = _AILeadSelection.model_validate(json.loads(cleaned))
    candidates = {finding.finding_id: finding for finding in story.findings}
    selected = candidates.get(selection.selected_finding_id)
    if selected is None:
        raise ValueError("AI selected a finding outside the candidate set.")
    alternatives = list(dict.fromkeys(selection.alternative_finding_ids))
    if any(identifier not in candidates for identifier in alternatives):
        raise ValueError("AI returned an unsupported alternative finding.")
    if selection.selected_finding_id in alternatives:
        raise ValueError("The selected finding cannot also be an alternative.")
    if len(candidates) > 1 and not alternatives:
        raise ValueError("AI must retain at least one alternative candidate.")
    selected_evidence = {reference.evidence_id for reference in selected.evidence_refs}
    if not set(selection.cited_evidence_refs).issubset(selected_evidence):
        raise ValueError("AI cited evidence outside the selected finding.")
    reason = selection.why_this_was_prioritized.strip()
    if len([part for part in re.split(r"[.!?]+", reason) if part.strip()]) > 2:
        raise ValueError("AI priority explanation exceeds two sentences.")
    evidence_text = _priority_prompt(story, "English")
    if not _number_tokens(reason).issubset(_number_tokens(evidence_text)):
        raise ValueError("AI priority explanation introduced an unsupported number.")
    if re.search(r"\b(root cause|caused by|business impact|service target|sla)\b", reason, re.I):
        raise ValueError("AI priority explanation introduced an unsupported claim.")
    if re.search(r"\b(finding|candidate|rank.?score|journey|mapping)\b", reason, re.I):
        raise ValueError("AI priority explanation exposed internal terminology.")
    return StoryPriority(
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
