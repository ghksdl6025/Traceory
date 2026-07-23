"""Small, deterministic process-mining calculations on normalized event logs."""

from collections import Counter, defaultdict
from statistics import mean, median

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
    return Counter(
        tuple(group["activity"].astype(str))
        for _, group in work.groupby("case_id", sort=False)
    )


def discover_dfg(
    df: pd.DataFrame,
) -> tuple[Counter[Edge], dict[Edge, dict[str, float]], Counter[str], Counter[str]]:
    """Calculate directly-follows frequency, performance, start, and end data."""
    work = ordered_events(df)
    frequency: Counter[Edge] = Counter()
    waits: dict[Edge, list[float]] = defaultdict(list)
    starts: Counter[str] = Counter()
    ends: Counter[str] = Counter()

    for _, group in work.groupby("case_id", sort=False):
        events = list(
            group[["activity", "timestamp"]].itertuples(index=False, name=None)
        )
        if not events:
            continue
        starts[str(events[0][0])] += 1
        ends[str(events[-1][0])] += 1
        for (source, timestamp), (target, next_timestamp) in zip(
            events, events[1:]
        ):
            edge = (str(source), str(target))
            frequency[edge] += 1
            waits[edge].append((next_timestamp - timestamp).total_seconds())

    performance = {
        edge: {
            "mean": mean(values),
            "median": median(values),
            "min": min(values),
            "max": max(values),
        }
        for edge, values in waits.items()
    }
    return frequency, performance, starts, ends
