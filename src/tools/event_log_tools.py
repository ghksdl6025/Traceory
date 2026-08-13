"""Local event-log calculations exposed through function tools and MCP."""

from difflib import SequenceMatcher
from pathlib import Path
import re
from typing import List

import pandas as pd

from tools.event_log_io import read_event_log
from tools.process_mining_core import ordered_events, variant_counts

CASE_ID_CANDIDATES = [
    "case_id", "case:concept:name", "Case ID", "order_id", "ticket_id", "case", "id", "ID"
]
ACTIVITY_CANDIDATES = ["activity", "activity_name", "concept:name", "Activity", "task"]
TIMESTAMP_CANDIDATES = ["timestamp", "time:timestamp", "Timestamp", "Complete Timestamp", "completeTime"]
_ACTIVITY_QUERY_STOPWORDS = {"activity", "process", "stage", "step", "task"}

# =========================
# Data loading
# =========================

def load_log(event_log_path: str | Path | None = None) -> pd.DataFrame:
    """Load an event log and normalize required process-mining columns."""
    if event_log_path is None:
        raise ValueError("event_log_path is required; no sample log is used implicitly.")
    df = read_event_log(event_log_path)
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
    grouped = df.groupby("case_id", sort=False)
    wait_df = pd.DataFrame({
        "case_id": df["case_id"],
        "activity": df["activity"],
        "next_activity": grouped["activity"].shift(-1),
        "waiting_hours": (
            grouped["timestamp"].shift(-1) - df["timestamp"]
        ).dt.total_seconds() / 3600,
    }).dropna(subset=["next_activity"])

    if wait_df.empty:
        return []

    wait_df["transition"] = wait_df["activity"] + " -> " + wait_df["next_activity"]

    result = (
        wait_df.groupby("transition")
        .agg(
            waiting_hours=("waiting_hours", "mean"),
            count=("case_id", "size"),
            case_count=("case_id", "nunique"),
            max_waiting_hours=("waiting_hours", "max"),
        )
        .reset_index()
        .sort_values("waiting_hours", ascending=False)
    )
    valid_waits = wait_df.dropna(subset=["waiting_hours"])
    if not valid_waits.empty:
        longest_rows = valid_waits.loc[
            valid_waits.groupby("transition")["waiting_hours"].idxmax(),
            ["transition", "case_id"],
        ].rename(columns={"case_id": "max_wait_case_id"})
        result = result.merge(longest_rows, on="transition", how="left")

    return result.to_dict(orient="records")


def detect_rework_loops_core(
    event_log_path: str | Path | None = None,
    *,
    event_log: pd.DataFrame | None = None,
) -> List[dict]:
    """Detect rework from complete variants and repeated activity patterns."""
    df = event_log.copy() if event_log is not None else load_log(event_log_path)
    variants = variant_counts(df)
    df = ordered_events(df)
    rows = []
    sequences = df.groupby("case_id", sort=False)["activity"].agg(tuple)
    repeated_counts = (
        df.groupby(["case_id", "activity"], sort=False)
        .size()
        .loc[lambda values: values > 1]
    )

    for case_id, counts in repeated_counts.groupby(level=0, sort=False):
        activities = list(sequences.loc[case_id])
        repeated = [
            {"activity": activity, "count": int(count)}
            for (_, activity), count in counts.items()
        ]
        rows.append(
            {
                "algorithm": "variant_repetition_heuristic",
                "basis": "direct_variant_statistics",
                "case_id": str(case_id),
                "variant": " -> ".join(activities),
                "variant_case_count": int(variants.get(tuple(activities), 1)),
                "repeated_activities": repeated,
                "two_step_loops": _two_step_loops(activities),
                "repeat_count": int(sum(item["count"] - 1 for item in repeated)),
                "activity_sequence": activities,
            }
        )

    return sorted(rows, key=lambda row: (-row["repeat_count"], row["case_id"]))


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


def resolve_activity_labels(keyword: str, activities: list[str]) -> list[str]:
    """Resolve a business term against activity labels already present in the log."""
    query_tokens = [
        token
        for token in _activity_tokens(keyword)
        if token not in _ACTIVITY_QUERY_STOPWORDS
    ]
    if not query_tokens:
        return []

    matches = []
    for activity in sorted(set(activities)):
        activity_tokens = _activity_tokens(activity)
        token_scores = [
            max((_activity_token_score(query, token) for token in activity_tokens), default=0.0)
            for query in query_tokens
        ]
        if token_scores and min(token_scores) >= 0.8:
            matches.append((sum(token_scores) / len(token_scores), activity))
    return [activity for _, activity in sorted(matches, key=lambda item: (-item[0], item[1]))]


def activity_labels_mentioned(text: str, activities: list[str]) -> list[str]:
    """Return activity labels whose meaningful tokens are present in free text."""
    text_tokens = _activity_tokens(text)
    matches = []
    for activity in sorted(set(activities)):
        label_tokens = [
            token for token in _activity_tokens(activity)
            if token not in _ACTIVITY_QUERY_STOPWORDS
        ]
        if label_tokens and all(
            max((_activity_token_score(label, token) for token in text_tokens), default=0.0) >= 0.8
            for label in label_tokens
        ):
            matches.append(activity)
    return matches


def _activity_tokens(value: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", value.casefold())


def _activity_token_score(left: str, right: str) -> float:
    if left == right:
        return 1.0
    shorter, longer = sorted((left, right), key=len)
    if len(shorter) >= 3 and longer.startswith(shorter):
        return 0.9
    shared_prefix = 0
    for a, b in zip(left, right):
        if a != b:
            break
        shared_prefix += 1
    if shared_prefix >= 5 and shared_prefix / len(shorter) >= 0.8:
        return 0.85
    if shared_prefix >= 4:
        return SequenceMatcher(None, left, right).ratio()
    return 0.0

def find_transitions_by_keyword_core(keyword: str, event_log_path: str | Path | None = None) -> List[dict]:
    df = load_log(event_log_path).sort_values(["case_id", "timestamp"])
    matched_activities = set(resolve_activity_labels(keyword, df["activity"].tolist()))

    rows = []

    for case_id, case_df in df.groupby("case_id"):
        events = case_df.sort_values("timestamp").to_dict(orient="records")

        for current, nxt in zip(events, events[1:]):
            from_activity = current["activity"]
            to_activity = nxt["activity"]

            if from_activity in matched_activities or to_activity in matched_activities:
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
            "message": f"No transitions found matching business term '{keyword}'."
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

                row = {
                    "case_id": str(case_id),
                    "from_activity": from_activity,
                    "to_activity": to_activity,
                    "waiting_hours": waiting_hours,
                }
                if current.get("source_row_number") is not None:
                    row["from_source_row_number"] = int(current["source_row_number"])
                if nxt.get("source_row_number") is not None:
                    row["to_source_row_number"] = int(nxt["source_row_number"])
                rows.append(row)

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
