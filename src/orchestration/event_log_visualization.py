from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from tools.process_mining_core import discover_dfg, variant_counts


def _pyplot():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def load_event_log_csv(path: Path):
    """Load a normalized event-log CSV."""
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


def write_process_visualization(csv_path: Path, output_dir: Path, prefix: str = "process_model") -> dict[str, str]:
    """Write DFG visualizations and a variant chart for an event-log CSV."""
    df = load_event_log_csv(csv_path)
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
    frequency, _, starts, ends = discover_dfg(df)
    return _save_dfg(frequency, starts, ends, path, "Frequency DFG")


def _save_dfg_performance(df, path: Path) -> Path:
    frequency, performance, starts, ends = discover_dfg(df)
    labels = {
        edge: _format_duration(metrics["mean"])
        for edge, metrics in performance.items()
    }
    return _save_dfg(
        frequency,
        starts,
        ends,
        path,
        "Performance DFG",
        edge_labels=labels,
    )


def _save_dfg(
    frequency,
    starts,
    ends,
    path: Path,
    title: str,
    edge_labels: dict | None = None,
) -> Path:
    import networkx as nx

    plt = _pyplot()
    graph = nx.DiGraph()
    graph.add_nodes_from(starts)
    graph.add_nodes_from(ends)
    graph.add_edges_from(frequency)
    if not graph:
        graph.add_node("No transitions")
    positions = nx.spring_layout(graph, seed=42)
    counts = list(frequency.values()) or [1]
    largest = max(counts)
    widths = [1 + 4 * frequency[edge] / largest for edge in graph.edges]
    colors = [
        "#b7ebc6" if node in starts else "#f7c6c7" if node in ends else "#b9d4ee"
        for node in graph.nodes
    ]

    figure, axis = plt.subplots(figsize=(12, 8))
    nx.draw_networkx(
        graph,
        positions,
        ax=axis,
        node_color=colors,
        node_size=2600,
        font_size=8,
        width=widths,
        arrowsize=18,
    )
    labels = edge_labels or {edge: str(count) for edge, count in frequency.items()}
    nx.draw_networkx_edge_labels(
        graph,
        positions,
        edge_labels=labels,
        ax=axis,
        font_size=7,
    )
    axis.set_title(title)
    axis.axis("off")
    figure.tight_layout()
    figure.savefig(path, dpi=180)
    plt.close(figure)
    return path


def _format_duration(seconds: float) -> str:
    if seconds >= 86400:
        return f"{seconds / 86400:.1f}d"
    if seconds >= 3600:
        return f"{seconds / 3600:.1f}h"
    return f"{seconds / 60:.1f}m"


def _save_variant_summary_chart(df, path: Path) -> Path:
    plt = _pyplot()
    variants = variant_counts(df)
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
