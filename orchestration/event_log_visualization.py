from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any


def load_event_log_csv(path: Path):
    """Load an event-log CSV and normalize columns used by PM4Py."""
    import pandas as pd

    if not path.exists():
        raise FileNotFoundError(f"Event log CSV not found: {path}")

    df = pd.read_csv(path)
    required = {"case_id", "activity", "timestamp"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing required event-log columns: {missing}")

    if "event_index" not in df.columns:
        df["event_index"] = range(len(df))
    if "resource" not in df.columns:
        df["resource"] = df.get("actor", "")
    if "lifecycle" not in df.columns:
        df["lifecycle"] = df.get("lifecycle_transition", "complete")

    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    if df["timestamp"].isna().any():
        raise ValueError("Some timestamps could not be parsed.")

    return df.sort_values(["case_id", "timestamp", "event_index"])


def prepare_pm4py_event_log(df):
    """Format a normalized DataFrame for PM4Py."""
    import pm4py

    return pm4py.format_dataframe(
        df,
        case_id="case_id",
        activity_key="activity",
        timestamp_key="timestamp",
    )


def write_process_visualization(csv_path: Path, output_dir: Path, prefix: str = "process_model") -> dict[str, str]:
    """Write PM4Py DFG visualizations and a variant chart for an event-log CSV."""
    df = prepare_pm4py_event_log(load_event_log_csv(csv_path))
    output_dir.mkdir(parents=True, exist_ok=True)

    files = {}
    files["frequency_png"] = str(_save_dfg_frequency(df, output_dir / f"{prefix}_frequency.png"))
    files["performance_png"] = str(_save_dfg_performance(df, output_dir / f"{prefix}_performance.png"))
    files["variants_png"] = str(_save_variant_summary_chart(df, output_dir / f"{prefix}_variants.png"))
    return files


def analyze_event_log_summary(csv_path: Path) -> dict[str, Any]:
    df = load_event_log_csv(csv_path)
    variants = Counter(
        " -> ".join(group.sort_values("timestamp")["activity"].tolist())
        for _, group in df.groupby("case_id")
    )
    return {
        "events": len(df),
        "cases": df["case_id"].nunique(),
        "activities": df["activity"].nunique(),
        "variants": dict(variants),
    }


def _save_dfg_frequency(df, path: Path) -> Path:
    import pm4py
    from pm4py.visualization.dfg import visualizer as dfg_visualizer

    dfg, start_activities, end_activities = pm4py.discover_dfg(df)
    parameters = {
        dfg_visualizer.Variants.FREQUENCY.value.Parameters.FORMAT: path.suffix.lstrip("."),
        "start_activities": start_activities,
        "end_activities": end_activities,
    }
    gviz = dfg_visualizer.apply(
        dfg,
        log=df,
        variant=dfg_visualizer.Variants.FREQUENCY,
        parameters=parameters,
    )
    dfg_visualizer.save(gviz, str(path))
    return path


def _save_dfg_performance(df, path: Path) -> Path:
    import pm4py
    from pm4py.visualization.dfg import visualizer as dfg_visualizer

    dfg, start_activities, end_activities = pm4py.discover_performance_dfg(df)
    parameters = {
        dfg_visualizer.Variants.PERFORMANCE.value.Parameters.FORMAT: path.suffix.lstrip("."),
        "start_activities": start_activities,
        "end_activities": end_activities,
    }
    gviz = dfg_visualizer.apply(
        dfg,
        log=df,
        variant=dfg_visualizer.Variants.PERFORMANCE,
        parameters=parameters,
    )
    dfg_visualizer.save(gviz, str(path))
    return path


def _save_variant_summary_chart(df, path: Path) -> Path:
    import matplotlib.pyplot as plt

    variants = Counter(
        " -> ".join(group.sort_values("timestamp")["activity"].tolist())
        for _, group in df.groupby("case_id")
    )
    labels = [f"V{i}" for i, _ in enumerate(variants.most_common(10), start=1)]
    values = [count for _, count in variants.most_common(10)]

    plt.figure(figsize=(8, 4))
    plt.bar(labels, values)
    plt.title("Top execution variants")
    plt.xlabel("Variant")
    plt.ylabel("Frequency")
    plt.tight_layout()
    plt.savefig(path, dpi=200)
    plt.close()
    return path
