"""Deterministic Process Story projection for built Journeys."""

from collections import defaultdict
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

from process_app.schemas.api_process_story import (
    ConfidenceAssessment,
    Limitation,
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
from tools.process_mining_core import discover_dfg, ordered_events


STAGE_GROUPING_VERSION = "1.0"
FINDING_ALGORITHM_VERSION = "none-b1"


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

    activity_order = _activity_order(journey, work)
    stages = _stages(activity_order, work, timed)
    transitions = _transitions(activity_order, timed)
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
    scope = ProcessScope(
        source_log_ids=journey.log_ids,
        case_count=int(work["case_id"].nunique()),
        event_count=len(work),
        start_at=_timestamp_iso(timed["timestamp"].min()) if not timed.empty else None,
        end_at=_timestamp_iso(timed["timestamp"].max()) if not timed.empty else None,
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
        limitations=limitations,
        provenance=provenance,
        generated_at=datetime.now(UTC).isoformat(),
    )


def _activity_order(journey, work: pd.DataFrame) -> list[str]:
    confirmed = [step.activity_name for step in journey.confirmed_steps if step.included]
    ordered = list(dict.fromkeys(confirmed))
    return ordered + [
        activity for activity in work["activity"].tolist() if activity not in ordered
    ]


def _stages(activity_order: list[str], work: pd.DataFrame, timed: pd.DataFrame) -> list[ProcessStage]:
    starts: set[str] = set()
    ends: set[str] = set()
    if not timed.empty:
        _, _, start_counts, end_counts = discover_dfg(timed)
        starts, ends = set(start_counts), set(end_counts)
    stages = []
    for position, activity in enumerate(dict.fromkeys(activity_order), start=1):
        events = work[work["activity"] == activity]
        if events.empty:
            continue
        stages.append(
            ProcessStage(
                stage_id=f"stage-{position}",
                label=activity,
                activity_names=[activity],
                position=position,
                case_count=int(events["case_id"].nunique()),
                event_count=len(events),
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
    case_counts: dict[tuple[str, str], set[str]] = defaultdict(set)
    ordered = ordered_events(timed)
    for case_id, events in ordered.groupby("case_id", sort=False):
        for source, target in zip(events["activity"], events["activity"].iloc[1:]):
            case_counts[(str(source), str(target))].add(str(case_id))

    transitions = []
    for (source, target), count in sorted(frequency.items()):
        if source not in stage_ids or target not in stage_ids:
            continue
        transitions.append(
            ProcessTransition(
                transition_id=f"{stage_ids[source]}-to-{stage_ids[target]}",
                source_stage_id=stage_ids[source],
                target_stage_id=stage_ids[target],
                case_count=len(case_counts[(source, target)]),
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
