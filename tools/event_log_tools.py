"""Local event-log calculations exposed through function tools and MCP."""

from pathlib import Path
from typing import List

import pandas as pd
from agents import function_tool

LOG_PATH = "data/sample_log.csv"

# =========================
# Data loading
# =========================

def load_log(event_log_path: str | Path | None = None) -> pd.DataFrame:
    """Load the sample process event log used by the prototype."""
    df = pd.read_csv(event_log_path or LOG_PATH)
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    return df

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
