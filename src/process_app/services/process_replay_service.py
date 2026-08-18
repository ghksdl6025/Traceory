import math

import numpy as np
import pandas as pd

from process_app.schemas.api_cases import CaseFilterContext
from process_app.schemas.api_process_replay import (
    ProcessReplayEdgeState,
    ProcessReplayFrame,
    ProcessReplayNodeState,
    ProcessReplayResponse,
)
from process_app.services.analysis_cache import AnalysisCache
from process_app.services.case_scope import apply_case_filter_context
from process_app.services.log_profile_service import detect_log_mapping
from process_app.services.log_service import LogService


class ProcessReplayService:
    def __init__(self, log_service: LogService | None = None, cache: AnalysisCache | None = None) -> None:
        self.log_service = log_service or LogService()
        self.cache = cache or AnalysisCache()

    def build(
        self,
        log_id: str,
        frame_limit: int = 180,
        filter_context: CaseFilterContext | None = None,
    ) -> ProcessReplayResponse | None:
        log = self.log_service.get_log(log_id)
        if log is None:
            return None

        context = filter_context or CaseFilterContext(preset="all")
        cache_parameters = {
            "aggregation_version": "1",
            "frame_limit": frame_limit,
            "filter_context": context.model_dump(mode="json"),
        }
        cached = self.cache.get(log, "process_replay", cache_parameters, ProcessReplayResponse)
        if cached is not None:
            return cached

        frame = self.log_service.read_frame(log)
        mapping = log.column_mapping or detect_log_mapping(list(frame.columns))
        if not mapping.case_id_column or mapping.case_id_column not in frame.columns:
            raise ValueError("A case ID column is required for process replay.")
        if not mapping.activity_column or mapping.activity_column not in frame.columns:
            raise ValueError("An activity column is required for process replay.")

        work = frame.dropna(subset=[mapping.case_id_column, mapping.activity_column]).copy()
        work[mapping.case_id_column] = work[mapping.case_id_column].astype(str)
        work[mapping.activity_column] = work[mapping.activity_column].astype(str)
        timestamp_column = mapping.timestamp_column
        warnings: list[str] = []
        if not timestamp_column or timestamp_column not in work.columns:
            work["_ts"] = pd.NaT
            warnings.append("missing_timestamp")
        else:
            work["_ts"] = pd.to_datetime(work[timestamp_column], errors="coerce", utc=True)
            if work["_ts"].isna().any():
                warnings.append("timestamp_parse_failure")
            work = work.sort_values([mapping.case_id_column, "_ts"], na_position="last")

        suggested_filters = log.process_context.suggested_case_filters if log.process_context else []
        work = apply_case_filter_context(work, mapping, context, suggested_filters)
        scope_case_count = int(work[mapping.case_id_column].nunique())
        if work.empty:
            warnings.append("filter_returned_no_cases")

        timed = work.dropna(subset=["_ts"]).copy()
        timestamped_event_count = len(timed)
        unplaced_event_count = len(work) - timestamped_event_count
        replayable_case_count = int(timed[mapping.case_id_column].nunique()) if not timed.empty else 0
        result = ProcessReplayResponse(
            log_id=log_id,
            filter_context=context,
            scope_case_count=scope_case_count,
            replayable_case_count=replayable_case_count,
            event_count=len(work),
            timestamped_event_count=timestamped_event_count,
            unplaced_event_count=unplaced_event_count,
            warnings=warnings,
        )
        if timed.empty:
            return self.cache.set(log, "process_replay", cache_parameters, result)

        frames, bucket_seconds, start, end = _aggregate_frames(timed, mapping.case_id_column, mapping.activity_column, frame_limit)
        result = result.model_copy(update={
            "start_timestamp": start.isoformat(),
            "end_timestamp": end.isoformat(),
            "bucket_seconds": bucket_seconds,
            "frames": frames,
        })
        return self.cache.set(log, "process_replay", cache_parameters, result)


def _aggregate_frames(
    timed: pd.DataFrame,
    case_column: str,
    activity_column: str,
    frame_limit: int,
) -> tuple[list[ProcessReplayFrame], float, pd.Timestamp, pd.Timestamp]:
    start = timed["_ts"].min()
    end = timed["_ts"].max()
    duration_seconds = max(0.0, float((end - start).total_seconds()))
    frame_count = 1 if duration_seconds == 0 else min(frame_limit, max(2, int(math.ceil(duration_seconds)) + 1))
    bucket_seconds = duration_seconds / (frame_count - 1) if frame_count > 1 else 0.0

    timed = timed.sort_values([case_column, "_ts"]).copy()
    timed["_frame"] = _frame_indices(timed["_ts"], start, bucket_seconds, frame_count)

    node_counts: dict[int, list[ProcessReplayNodeState]] = {}
    for (frame_index, activity), count in timed.groupby(["_frame", activity_column], sort=False).size().items():
        node_counts.setdefault(int(frame_index), []).append(
            ProcessReplayNodeState(activity=str(activity), event_count=int(count))
        )

    grouped = timed.groupby(case_column, sort=False)
    boundaries = grouped["_frame"].agg(["min", "max"])
    started = np.zeros(frame_count, dtype=np.int64)
    completed = np.zeros(frame_count, dtype=np.int64)
    for row in boundaries.itertuples(index=False):
        started[int(row.min)] += 1
        completed[int(row.max)] += 1

    transitions = timed[[case_column, activity_column, "_frame"]].copy()
    transitions["source"] = transitions[activity_column].astype(str)
    transitions["target"] = grouped[activity_column].shift(-1)
    transitions["target_frame"] = grouped["_frame"].shift(-1)
    transitions = transitions.dropna(subset=["target", "target_frame"])

    edge_differences: dict[tuple[str, str], np.ndarray] = {}
    edge_movement: dict[tuple[str, str], np.ndarray] = {}
    for source, target, source_frame, target_frame in transitions[
        ["source", "target", "_frame", "target_frame"]
    ].itertuples(index=False, name=None):
        source = str(source)
        target = str(target)
        source_frame = int(source_frame)
        target_frame = int(target_frame)
        key = (source, target)
        movement = edge_movement.setdefault(key, np.zeros(frame_count, dtype=np.int64))
        movement[target_frame] += 1
        if target_frame > source_frame:
            difference = edge_differences.setdefault(key, np.zeros(frame_count + 1, dtype=np.int64))
            difference[source_frame] += 1
            difference[target_frame] -= 1

    edge_waiting = {
        key: np.cumsum(difference[:-1])
        for key, difference in edge_differences.items()
    }
    event_counts = timed.groupby("_frame").size().to_dict()
    started_total = 0
    completed_total = 0
    replay_frames: list[ProcessReplayFrame] = []
    for index in range(frame_count):
        started_total += int(started[index])
        completed_total += int(completed[index])
        edge_states: list[ProcessReplayEdgeState] = []
        moving_total = 0
        waiting_total = 0
        for key in set(edge_movement) | set(edge_waiting):
            moving_count = int(edge_movement[key][index]) if key in edge_movement else 0
            waiting_count = int(edge_waiting[key][index]) if key in edge_waiting else 0
            if not moving_count and not waiting_count:
                continue
            moving_total += moving_count
            waiting_total += waiting_count
            edge_states.append(ProcessReplayEdgeState(
                source=key[0],
                target=key[1],
                moving_count=moving_count,
                waiting_count=waiting_count,
            ))
        timestamp = start if frame_count == 1 else min(end, start + pd.to_timedelta(index * bucket_seconds, unit="s"))
        replay_frames.append(ProcessReplayFrame(
            timestamp=timestamp.isoformat(),
            started_case_count=int(started[index]),
            active_case_count=max(0, started_total - completed_total),
            completed_case_count=int(completed[index]),
            completed_case_total=completed_total,
            event_count=int(event_counts.get(index, 0)),
            moving_count=moving_total,
            waiting_count=waiting_total,
            nodes=node_counts.get(index, []),
            edges=sorted(edge_states, key=lambda edge: (-edge.waiting_count, -edge.moving_count, edge.source, edge.target)),
        ))
    return replay_frames, bucket_seconds, start, end


def _frame_indices(
    timestamps: pd.Series,
    start: pd.Timestamp,
    bucket_seconds: float,
    frame_count: int,
) -> np.ndarray:
    if frame_count == 1 or bucket_seconds == 0:
        return np.zeros(len(timestamps), dtype=np.int64)
    offsets = (timestamps - start).dt.total_seconds().to_numpy(dtype=float)
    return np.floor(offsets / bucket_seconds + 1e-9).astype(np.int64).clip(0, frame_count - 1)
