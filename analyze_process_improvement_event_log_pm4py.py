from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd
import pm4py


EVENT_LOG_PATH = Path("logs") / "process_improvement_event_log.csv"


def load_process_improvement_event_log(path: Path = EVENT_LOG_PATH) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(
            f"Unified process improvement event log not found: {path}.\n"
            "Run: python export_process_improvement_event_log.py"
        )

    df = pd.read_csv(path)

    required_columns = {"case_id", "activity", "timestamp", "resource"}
    missing = required_columns - set(df.columns)

    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")

    if df["timestamp"].isna().any():
        raise ValueError("Some timestamps could not be parsed.")

    df = df.sort_values(["case_id", "timestamp", "event_index"])

    # PM4Py formatting: case id, activity, timestamp
    df = pm4py.format_dataframe(
        df,
        case_id="case_id",
        activity_key="activity",
        timestamp_key="timestamp",
    )

    return df


def print_basic_summary(df: pd.DataFrame) -> None:
    print("\n" + "=" * 80)
    print("BASIC PROCESS IMPROVEMENT EVENT LOG SUMMARY")
    print("=" * 80)

    print(f"Number of events: {len(df)}")
    print(f"Number of traces/runs: {df['case_id'].nunique()}")
    print(f"Number of activities: {df['activity'].nunique()}")
    print(f"Number of resources/agents: {df['resource'].nunique()}")

    print("\nActivities:")
    for activity, count in df["activity"].value_counts().items():
        print(f"- {activity}: {count}")

    print("\nResources:")
    for resource, count in df["resource"].value_counts().items():
        print(f"- {resource}: {count}")


def print_process_improvement_fields(df: pd.DataFrame) -> None:
    print("\n" + "=" * 80)
    print("PROCESS IMPROVEMENT FIELD SUMMARY")
    print("=" * 80)

    for column in [
        "route",
        "selected_specialist",
        "main_trace_id",
        "final_status",
        "action_type",
        "risk_level",
        "human_approval_required",
        "real_execution_performed",
    ]:
        if column not in df.columns:
            continue

        values = df[column].dropna()
        values = values[values.astype(str) != ""]

        if values.empty:
            continue

        print(f"\n{column}:")
        for value, count in values.astype(str).value_counts().items():
            print(f"- {value}: {count}")


def print_variants(df: pd.DataFrame) -> None:
    print("\n" + "=" * 80)
    print("VARIANT SUMMARY")
    print("=" * 80)

    variants = []

    for case_id, group in df.groupby("case_id"):
        activities = tuple(group.sort_values("timestamp")["activity"].tolist())
        variants.append(activities)

    counter = Counter(variants)

    for i, (variant, count) in enumerate(counter.most_common(), start=1):
        print(f"\nVariant {i} | frequency={count}")
        print(" -> ".join(variant))


def print_directly_follows_summary(df: pd.DataFrame) -> None:
    print("\n" + "=" * 80)
    print("DIRECTLY-FOLLOWS SUMMARY")
    print("=" * 80)

    dfg_counter = Counter()

    for case_id, group in df.groupby("case_id"):
        activities = group.sort_values("timestamp")["activity"].tolist()

        for a, b in zip(activities, activities[1:]):
            dfg_counter[(a, b)] += 1

    for (a, b), count in dfg_counter.most_common():
        print(f"- {a} -> {b}: {count}")


def print_pm4py_dfg(df: pd.DataFrame) -> None:
    print("\n" + "=" * 80)
    print("PM4PY DFG DISCOVERY")
    print("=" * 80)

    try:
        dfg, start_activities, end_activities = pm4py.discover_dfg(df)

        print("\nStart activities:")
        print(start_activities)

        print("\nEnd activities:")
        print(end_activities)

        print("\nDFG edges:")
        for edge, value in sorted(dfg.items(), key=lambda x: str(x[0])):
            print(f"- {edge}: {value}")

    except Exception as e:
        print("PM4Py DFG discovery failed.")
        print(f"Reason: {e}")


def print_duration_summary(df: pd.DataFrame) -> None:
    print("\n" + "=" * 80)
    print("TRACE DURATION SUMMARY")
    print("=" * 80)

    durations = []

    for case_id, group in df.groupby("case_id"):
        group = group.sort_values("timestamp")
        start = group["timestamp"].iloc[0]
        end = group["timestamp"].iloc[-1]
        duration_seconds = (end - start).total_seconds()

        durations.append(
            {
                "case_id": case_id,
                "events": len(group),
                "duration_seconds": duration_seconds,
            }
        )

    duration_df = pd.DataFrame(durations)

    print(duration_df.to_string(index=False))

    if not duration_df.empty:
        print("\nAverage trace duration seconds:", duration_df["duration_seconds"].mean())


def print_resource_handoffs(df: pd.DataFrame) -> None:
    print("\n" + "=" * 80)
    print("RESOURCE / AGENT HANDOFF SUMMARY")
    print("=" * 80)

    handoffs = Counter()

    for case_id, group in df.groupby("case_id"):
        resources = group.sort_values("timestamp")["resource"].tolist()

        for a, b in zip(resources, resources[1:]):
            handoffs[(a, b)] += 1

    for (a, b), count in handoffs.most_common():
        print(f"- {a} -> {b}: {count}")


def main() -> None:
    try:
        df = load_process_improvement_event_log()
    except FileNotFoundError as e:
        print(e)
        return

    print_basic_summary(df)
    print_process_improvement_fields(df)
    print_variants(df)
    print_directly_follows_summary(df)
    print_pm4py_dfg(df)
    print_duration_summary(df)
    print_resource_handoffs(df)

    print("\n" + "=" * 80)
    print("DONE")
    print("=" * 80)
    print("This confirms that the unified process improvement event log can be analyzed with process mining views.")


if __name__ == "__main__":
    main()
