from __future__ import annotations

from collections import Counter
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd
import pm4py
from pm4py.visualization.dfg import visualizer as dfg_visualizer


EVENT_LOG_PATH = Path("logs") / "process_improvement_event_log.csv"
OUTPUT_DIR = Path("logs") / "visualizations"


def load_event_log() -> pd.DataFrame:
    """Load the unified process improvement event log for PM4Py visualizations."""
    if not EVENT_LOG_PATH.exists():
        raise FileNotFoundError(
            f"{EVENT_LOG_PATH} not found. Run: python scripts/export_process_improvement_event_log.py"
        )

    df = pd.read_csv(EVENT_LOG_PATH)
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df = df.sort_values(["case_id", "timestamp", "event_index"])

    df = pm4py.format_dataframe(
        df,
        case_id="case_id",
        activity_key="activity",
        timestamp_key="timestamp",
    )

    return df


def save_dfg_frequency(df: pd.DataFrame) -> None:
    """Save the frequency directly-follows graph PNG."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    dfg, start_activities, end_activities = pm4py.discover_dfg(df)

    parameters = {
        dfg_visualizer.Variants.FREQUENCY.value.Parameters.FORMAT: "png",
        "start_activities": start_activities,
        "end_activities": end_activities,
    }

    gviz = dfg_visualizer.apply(
        dfg,
        log=df,
        variant=dfg_visualizer.Variants.FREQUENCY,
        parameters=parameters,
    )

    output_path = OUTPUT_DIR / "agent_execution_dfg_frequency.png"
    dfg_visualizer.save(gviz, str(output_path))

    print(f"Saved frequency DFG to: {output_path}")


def save_dfg_performance(df: pd.DataFrame) -> None:
    """Save the performance directly-follows graph PNG."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    dfg, start_activities, end_activities = pm4py.discover_performance_dfg(df)

    parameters = {
        dfg_visualizer.Variants.PERFORMANCE.value.Parameters.FORMAT: "png",
        "start_activities": start_activities,
        "end_activities": end_activities,
    }

    gviz = dfg_visualizer.apply(
        dfg,
        log=df,
        variant=dfg_visualizer.Variants.PERFORMANCE,
        parameters=parameters,
    )

    output_path = OUTPUT_DIR / "agent_execution_dfg_performance.png"
    dfg_visualizer.save(gviz, str(output_path))

    print(f"Saved performance DFG to: {output_path}")


def save_variant_summary_chart(df: pd.DataFrame) -> None:
    """Save a chart of the most common process improvement execution variants."""
    import matplotlib.pyplot as plt

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    variants = []

    for case_id, group in df.groupby("case_id"):
        activities = tuple(group.sort_values("timestamp")["activity"].tolist())
        variants.append(" -> ".join(activities))

    counter = Counter(variants)

    labels = []
    values = []

    for i, (variant, count) in enumerate(counter.most_common(10), start=1):
        labels.append(f"V{i}")
        values.append(count)
        print(f"V{i}: frequency={count}")
        print(variant)
        print()

    plt.figure(figsize=(8, 4))
    plt.bar(labels, values)
    plt.title("Top agent execution variants")
    plt.xlabel("Variant")
    plt.ylabel("Frequency")
    plt.tight_layout()

    output_path = OUTPUT_DIR / "agent_execution_variants.png"
    plt.savefig(output_path, dpi=200)
    plt.close()

    print(f"Saved variant chart to: {output_path}")


def main() -> None:
    """Generate PM4Py visualizations for the current unified event log."""
    df = load_event_log()

    print("Loaded event log")
    print(f"Events: {len(df)}")
    print(f"Cases: {df['case_id'].nunique()}")
    print(f"Activities: {df['activity'].nunique()}")

    save_dfg_frequency(df)
    save_dfg_performance(df)
    save_variant_summary_chart(df)


if __name__ == "__main__":
    main()
