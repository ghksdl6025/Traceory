"""Deterministic Process Story projection for built Journeys."""

from collections import defaultdict
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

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
    StoryProvenance,
)
from process_app.services.analysis_cache import AnalysisCache
from process_app.services.journey_service import JourneyService
from process_app.services.log_service import LogService
from tools.event_log_io import read_event_log
from tools.event_log_tools import detect_rework_loops_core
from tools.process_mining_core import discover_dfg, ordered_events, variant_counts


STAGE_GROUPING_VERSION = "1.2"
FINDING_ALGORITHM_VERSION = "rework-long-wait-v1"
RANK_IMPACT_WEIGHT = 0.50
RANK_MAGNITUDE_WEIGHT = 0.30
RANK_CONFIDENCE_WEIGHT = 0.20
REWORK_MAGNITUDE_SATURATION = 0.25
LONG_WAIT_MIN_SAMPLES = 5
LONG_WAIT_IQR_MULTIPLIER = 1.5
LONG_WAIT_MEDIAN_MULTIPLIER = 2
LONG_WAIT_MAGNITUDE_SATURATION = 3
MAX_EVIDENCE_REFS = 5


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
    ) -> None:
        self.journeys = journey_service or JourneyService()
        self.logs = log_service or LogService()
        self.cache = cache or AnalysisCache()

    def get(self, journey_id: str) -> ProcessStory:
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
            return cached

        try:
            frame = read_event_log(Path(log.stored_path))
            story = _compose_story(journey, frame, provenance)
        except (OSError, ValueError, KeyError) as error:
            raise ProcessStoryError(
                422,
                "confirmed_mapping_required",
                f"The confirmed Journey mapping cannot produce a process story: {error}",
            ) from error
        return self.cache.set(log, "process_story", parameters, story)


def _compose_story(journey, frame: pd.DataFrame, provenance: StoryProvenance) -> ProcessStory:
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
                message="Some events have no usable timestamp and were excluded from transition timing.",
            )
        )
    if timed.empty:
        limitations.append(
            Limitation(
                code="duration_unavailable",
                message="No usable timestamps are available for transition timing.",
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
                message="Fewer than five direct transitions are available for a stable process view.",
            )
        )
    if len(stages) > 9:
        limitations.append(
            Limitation(
                code="ungrouped_stages",
                message="This Journey has more than nine confirmed steps; use the advanced map for the full detail.",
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
        title=f"{journey.case_label} process story",
        summary=(
            f"{scope.case_count} cases move through {len(stages)} confirmed steps."
        ),
        lifecycle_status="degraded" if degraded else "ready",
        perspective=ProcessPerspective(
            case_label=journey.case_label,
            case_id_source="generated Journey event log case_id",
            activity_source="user-confirmed Journey steps",
            timestamp_source="user-confirmed Journey steps",
            confirmed_by_user=True,
        ),
        scope=scope,
        confidence=confidence,
        stages=stages,
        transitions=transitions,
        primary_path_stage_ids=primary_path_stage_ids,
        branch_stage_ids=branch_stage_ids,
        findings=findings,
        priority_finding_id=findings[0].finding_id if findings else None,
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
                    f"{excluded_count} direct transitions with missing, unparsable, or "
                    "negative timestamps were excluded from long-wait detection."
                ),
            )
        )
    if insufficient_edges:
        limitations.append(
            Limitation(
                code="long_wait_insufficient_samples",
                message=(
                    f"{insufficient_edges} direct transitions had fewer than "
                    f"{LONG_WAIT_MIN_SAMPLES} valid timing observations and were not "
                    "evaluated for statistical long waits."
                ),
            )
        )
    if zero_baseline_edges:
        limitations.append(
            Limitation(
                code="long_wait_zero_baseline",
                message=(
                    f"{zero_baseline_edges} direct transitions had a zero median and "
                    "IQR, so no statistical long-wait finding was created for them."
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
    return ProcessFinding(
        finding_id=f"long-wait-{sha256('|'.join(edge).encode()).hexdigest()[:12]}",
        finding_type="long_wait",
        title=f"Long wait from {source} to {target}",
        observed_fact=(
            f"{len(case_ids)} of {total_case_count} cases ({len(case_ids) / total_case_count:.1%}) "
            f"waited longer than the usual {source} -> {target} range. "
            f"{len(affected)} of {sample_count} valid transitions exceeded the "
            f"{threshold:.0f}-second statistical threshold (median {median:.0f}s, "
            f"p90 {p90:.0f}s; Q3 + 1.5 x IQR or 2 x median). "
            f"{excluded_count} transitions were excluded."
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
            "No confirmed SLA was available; this is a statistical outlier finding only."
        ],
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
        title = f"Repeated {activity}"
        observed_fact = (
            f"{affected_case_count} of {total_case_count} cases ({affected_case_count / total_case_count:.1%}) "
            f"repeated {activity} {occurrence_count} times, adding {occurrence_count} extra events."
        )
    else:
        middle = via[0]
        title = f"Returned from {middle} to {activity}"
        observed_fact = (
            f"{affected_case_count} of {total_case_count} cases ({affected_case_count / total_case_count:.1%}) "
            f"contain {activity} -> {middle} -> {activity} {occurrence_count} times."
        )
    return ProcessFinding(
        finding_id=f"rework-{sha256('|'.join(pattern).encode()).hexdigest()[:12]}",
        finding_type="rework",
        title=title,
        observed_fact=observed_fact,
        severity=_severity(rank_score),
        rank_score=rank_score,
        confidence=confidence,
        affected_case_count=affected_case_count,
        affected_case_ids=case_ids,
        stage_ids=list(dict.fromkeys(stage_id_list)),
        evidence_refs=evidence_refs,
        limitations=["Repeated steps are not necessarily harmful rework."],
    )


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
