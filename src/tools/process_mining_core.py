"""Small, deterministic process-mining calculations on normalized event logs."""

from collections import Counter

import pandas as pd

Edge = tuple[str, str]


def ordered_events(df: pd.DataFrame) -> pd.DataFrame:
    """Return events in stable case/timestamp/source order."""
    work = df.reset_index(names="_source_order")
    return work.sort_values(
        ["case_id", "timestamp", "_source_order"],
        kind="mergesort",
    )


def variant_counts(df: pd.DataFrame) -> Counter[tuple[str, ...]]:
    """Count complete activity sequences per case."""
    work = ordered_events(df)
    variants = work.groupby("case_id", sort=False)["activity"].agg(tuple)
    return Counter(variants)


def discover_dfg(
    df: pd.DataFrame,
) -> tuple[Counter[Edge], dict[Edge, dict[str, float]], Counter[str], Counter[str]]:
    """Calculate directly-follows frequency, performance, start, and end data."""
    work = ordered_events(df)
    grouped = work.groupby("case_id", sort=False)
    starts = Counter(grouped["activity"].first().astype(str))
    ends = Counter(grouped["activity"].last().astype(str))
    edges = pd.DataFrame(
        {
            "source": work["activity"].astype(str),
            "target": grouped["activity"].shift(-1),
            "waiting": (grouped["timestamp"].shift(-1) - work["timestamp"]).dt.total_seconds(),
        }
    ).dropna(subset=["target"])
    edge_groups = edges.groupby(["source", "target"], sort=False)
    frequency = Counter({tuple(key): int(value) for key, value in edge_groups.size().items()})
    timing = edge_groups["waiting"].agg(["mean", "median", "min", "max"])
    performance = {
        tuple(edge): {name: float(value) for name, value in row.items()}
        for edge, row in timing.to_dict(orient="index").items()
    }
    return frequency, performance, starts, ends
