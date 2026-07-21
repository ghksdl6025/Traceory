"""Local event-log calculations exposed through function tools and MCP."""

from pathlib import Path
from typing import List

import pandas as pd
from agents import function_tool
from pm4py.statistics.traces.generic.pandas import case_statistics

LOG_PATH = "data/sample_log.csv"
CASE_ID_CANDIDATES = ["case_id", "case:concept:name", "Case ID", "case", "id", "ID"]
ACTIVITY_CANDIDATES = ["activity", "activity_name", "concept:name", "Activity", "task"]
TIMESTAMP_CANDIDATES = ["timestamp", "time:timestamp", "Timestamp", "Complete Timestamp", "completeTime"]

# =========================
# Data loading
# =========================

def load_log(event_log_path: str | Path | None = None) -> pd.DataFrame:
    """Load an event log and normalize required process-mining columns."""
    df = pd.read_csv(event_log_path or LOG_PATH)
    case_col = _find_column(df, CASE_ID_CANDIDATES)
    activity_col = _find_column(df, ACTIVITY_CANDIDATES)
    timestamp_col = _find_column(df, TIMESTAMP_CANDIDATES)

    missing = [
        name
        for name, column in {
            "case_id": case_col,
            "activity": activity_col,
            "timestamp": timestamp_col,
        }.items()
        if column is None
    ]
    if missing:
        raise ValueError(f"Missing required event-log columns: {', '.join(missing)}")

    normalized = df.copy()
    normalized["case_id"] = normalized[case_col].astype(str)
    normalized["activity"] = normalized[activity_col].astype(str)
    normalized["timestamp"] = pd.to_datetime(
        normalized[timestamp_col],
        errors="coerce",
    )
    if normalized["timestamp"].isna().all():
        raise ValueError(f"Timestamp column could not be parsed: {timestamp_col}")
    return normalized


def _find_column(df: pd.DataFrame, candidates: list[str]) -> str | None:
    """Return the first matching column, allowing common case variants."""
    columns = list(df.columns)
    for candidate in candidates:
        if candidate in columns:
            return candidate

    lowered = {str(column).lower(): column for column in columns}
    for candidate in candidates:
        match = lowered.get(candidate.lower())
        if match is not None:
            return str(match)
    return None

# =========================
# Core functions
# =========================

def get_activity_statistics_core(event_log_path: str | Path | None = None) -> List[dict]:
    df = load_log(event_log_path)

    stats = (
        df.groupby("activity")
        .size()
        .reset_index(name="count")
        .sort_values("count", ascending=False)
    )

    return stats.to_dict(orient="records")

def get_case_durations_core(event_log_path: str | Path | None = None) -> List[dict]:
    df = load_log(event_log_path)

    durations = (
        df.groupby("case_id")["timestamp"]
        .agg(["min", "max"])
        .reset_index()
    )

    durations["duration_hours"] = (
        durations["max"] - durations["min"]
    ).dt.total_seconds() / 3600

    return durations[["case_id", "duration_hours"]].to_dict(orient="records")

def get_average_waiting_times_core(event_log_path: str | Path | None = None) -> List[dict]:
    df = load_log(event_log_path).sort_values(["case_id", "timestamp"])

    rows = []

    for case_id, case_df in df.groupby("case_id"):
        events = case_df.sort_values("timestamp").to_dict(orient="records")

        for current, nxt in zip(events, events[1:]):
            transition = f"{current['activity']} -> {nxt['activity']}"

            waiting_hours = (
                nxt["timestamp"] - current["timestamp"]
            ).total_seconds() / 3600

            rows.append({
                "case_id": str(case_id),
                "transition": transition,
                "waiting_hours": waiting_hours,
            })

    wait_df = pd.DataFrame(rows)

    if wait_df.empty:
        return []

    result = (
        wait_df.groupby("transition")["waiting_hours"]
        .mean()
        .reset_index()
        .sort_values("waiting_hours", ascending=False)
    )

    return result.to_dict(orient="records")


def detect_rework_loops_core(event_log_path: str | Path | None = None) -> List[dict]:
    """Detect rework with PM4Py variant statistics and repeated activity patterns."""
    df = load_log(event_log_path).sort_values(["case_id", "timestamp"])
    variants = _pm4py_variant_statistics(df)
    variant_by_sequence = {
        tuple(item["variant"]): item
        for item in variants
        if isinstance(item.get("variant"), list)
    }
    rows = []

    for case_id, case_df in df.groupby("case_id"):
        activities = case_df["activity"].tolist()
        repeated = [
            {"activity": activity, "count": int(count)}
            for activity, count in case_df["activity"].value_counts().items()
            if count > 1
        ]
        if repeated:
            variant = variant_by_sequence.get(tuple(activities), {})
            rows.append(
                {
                    "algorithm": "variant_repetition_heuristic",
                    "basis": "pm4py_variant_statistics",
                    "case_id": str(case_id),
                    "variant": " -> ".join(activities),
                    "variant_case_count": int(variant.get("case_count", 1)),
                    "repeated_activities": repeated,
                    "two_step_loops": _two_step_loops(activities),
                    "repeat_count": int(sum(item["count"] - 1 for item in repeated)),
                    "activity_sequence": activities,
                }
            )

    return sorted(rows, key=lambda row: (-row["repeat_count"], row["case_id"]))


def _pm4py_variant_statistics(df: pd.DataFrame) -> list[dict]:
    event_log = df.rename(
        columns={
            "case_id": "case:concept:name",
            "activity": "concept:name",
            "timestamp": "time:timestamp",
        }
    )
    stats = case_statistics.get_variant_statistics(
        event_log,
        parameters={
            "case_id_key": "case:concept:name",
            "activity_key": "concept:name",
            "timestamp_key": "time:timestamp",
        },
    )
    return [
        {
            "variant": _variant_to_list(item.get("variant", "")),
            "case_count": int(item.get("count", item.get("case:concept:name", 0))),
        }
        for item in stats
    ]


def _variant_to_list(variant) -> list[str]:
    if isinstance(variant, tuple):
        return [str(item) for item in variant]
    if isinstance(variant, list):
        return [str(item) for item in variant]
    return [part for part in str(variant).split(",") if part]


def _two_step_loops(activities: list[str]) -> list[dict]:
    loops = {}
    for first, middle, last in zip(activities, activities[1:], activities[2:]):
        if first == last and first != middle:
            key = (first, middle)
            loops[key] = loops.get(key, 0) + 1
    return [
        {"from_activity": first, "via_activity": middle, "count": count}
        for (first, middle), count in sorted(loops.items())
    ]

def find_transitions_by_keyword_core(keyword: str, event_log_path: str | Path | None = None) -> List[dict]:
    df = load_log(event_log_path).sort_values(["case_id", "timestamp"])
    keyword_lower = keyword.lower().strip()

    rows = []

    for case_id, case_df in df.groupby("case_id"):
        events = case_df.sort_values("timestamp").to_dict(orient="records")

        for current, nxt in zip(events, events[1:]):
            from_activity = current["activity"]
            to_activity = nxt["activity"]

            if (
                keyword_lower in from_activity.lower()
                or keyword_lower in to_activity.lower()
            ):
                waiting_hours = (
                    nxt["timestamp"] - current["timestamp"]
                ).total_seconds() / 3600

                rows.append({
                    "case_id": str(case_id),
                    "transition": f"{from_activity} -> {to_activity}",
                    "from_activity": from_activity,
                    "to_activity": to_activity,
                    "waiting_hours": waiting_hours,
                })

    if not rows:
        return [{
            "message": f"No transitions found containing keyword '{keyword}'."
        }]

    transition_df = pd.DataFrame(rows)

    result = (
        transition_df.groupby(["transition", "from_activity", "to_activity"])
        .agg(
            count=("case_id", "count"),
            average_waiting_hours=("waiting_hours", "mean"),
            min_waiting_hours=("waiting_hours", "min"),
            max_waiting_hours=("waiting_hours", "max"),
        )
        .reset_index()
        .sort_values("average_waiting_hours", ascending=False)
    )

    return result.to_dict(orient="records")

def get_transition_waiting_times_core(
    from_activity: str,
    to_activity: str,
    event_log_path: str | Path | None = None,
) -> dict:
    
    df = load_log(event_log_path).sort_values(["case_id", "timestamp"])

    rows = []

    for case_id, case_df in df.groupby("case_id"):
        events = case_df.sort_values("timestamp").to_dict(orient="records")

        for current, nxt in zip(events, events[1:]):
            if current["activity"] == from_activity and nxt["activity"] == to_activity:
                waiting_hours = (
                    nxt["timestamp"] - current["timestamp"]
                ).total_seconds() / 3600

                rows.append({
                    "case_id": str(case_id),
                    "from_activity": from_activity,
                    "to_activity": to_activity,
                    "waiting_hours": waiting_hours,
                })

    if not rows:
        return {
            "transition": f"{from_activity} -> {to_activity}",
            "message": "No matching directly-following transition found.",
            "per_case_waiting_times": [],
        }

    wait_df = pd.DataFrame(rows)

    return {
        "transition": f"{from_activity} -> {to_activity}",
        "average_waiting_hours": float(wait_df["waiting_hours"].mean()),
        "min_waiting_hours": float(wait_df["waiting_hours"].min()),
        "max_waiting_hours": float(wait_df["waiting_hours"].max()),
        "number_of_cases": int(len(wait_df)),
        "per_case_waiting_times": rows,
    }    

# =========================
# Agent tool wrappers
# =========================

@function_tool
def get_activity_statistics() -> List[dict]:
    """
    Return the frequency of each activity in the event log.
    Use this when the user asks about common activities, frequent activities,
    or activity distribution.
    """
    return get_activity_statistics_core()


@function_tool
def get_case_durations() -> List[dict]:
    """
    Return the duration of each case in hours.
    Use this when the user asks about slow cases, throughput time,
    or case duration.
    """
    return get_case_durations_core()

@function_tool
def get_average_waiting_times() -> List[dict]:
    """
    Return average waiting time between directly-following activities.
    Use this when the user asks about bottlenecks, delays, or where time is spent.
    """
    return get_average_waiting_times_core()


@function_tool
def detect_rework_loops() -> List[dict]:
    """
    Return cases that contain repeated activities, a simple rework-loop signal.
    Use this when the user asks about loops, rework, or workaround patterns.
    """
    return detect_rework_loops_core()

@function_tool
def find_transitions_by_keyword(keyword: str) -> List[dict]:
    """
    Find directly-following transitions where either activity contains the given keyword.
    Use this when the user refers to a business step ambiguously, such as approval,
    shipment, invoice, payment, delivery, or review.
    """
    return find_transitions_by_keyword_core(keyword)

@function_tool
def get_transition_waiting_times(from_activity: str, to_activity: str) -> dict:
    """
    Return per-case waiting times for a specific directly-following transition.
    Use this when the user asks whether a specific step is taking too long,
    whether an SLA is violated, or whether there are outlier cases.
    """
    return get_transition_waiting_times_core(from_activity, to_activity)
