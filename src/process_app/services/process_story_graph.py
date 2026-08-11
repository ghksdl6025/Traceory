"""Build the deterministic stage and transition graph used by Process Story."""

import pandas as pd

from process_app.schemas.api_process_story import ProcessStage, ProcessTransition
from tools.process_mining_core import discover_dfg, ordered_events, variant_counts


def representative_variant(work: pd.DataFrame) -> tuple[str, ...]:
    variants = variant_counts(work)
    return min(variants, key=lambda variant: (-variants[variant], variant))


def activity_order(journey, work: pd.DataFrame, primary_variant: tuple[str, ...]) -> list[str]:
    observed = ordered_events(work).copy()
    observed["_position"] = observed.groupby("case_id", sort=False).cumcount()
    median_positions = observed.groupby("activity", sort=False)["_position"].median()
    confirmed = {
        step.activity_name: index
        for index, step in enumerate(journey.confirmed_steps)
        if step.included
    }
    primary_activities = list(dict.fromkeys(primary_variant))
    remaining = sorted(
        set(observed["activity"].astype(str).unique()) - set(primary_activities),
        key=lambda activity: (
            median_positions.get(activity, float("inf")),
            confirmed.get(activity, len(confirmed)),
            activity,
        ),
    )
    return primary_activities + remaining


def stages(activity_order: list[str], work: pd.DataFrame, timed: pd.DataFrame) -> list[ProcessStage]:
    starts: set[str] = set()
    ends: set[str] = set()
    if not timed.empty:
        _, _, start_counts, end_counts = discover_dfg(timed)
        starts, ends = set(start_counts), set(end_counts)
    summary = work.groupby("activity", sort=False).agg(
        case_count=("case_id", "nunique"),
        event_count=("case_id", "size"),
    )
    result = []
    for position, activity in enumerate(dict.fromkeys(activity_order), start=1):
        if activity not in summary.index:
            continue
        values = summary.loc[activity]
        result.append(
            ProcessStage(
                stage_id=f"stage-{position}",
                label=activity,
                activity_names=[activity],
                position=position,
                case_count=int(values["case_count"]),
                event_count=int(values["event_count"]),
                is_start=activity in starts,
                is_end=activity in ends,
                grouping_source="deterministic",
            )
        )
    return result


def transitions(activity_order: list[str], timed: pd.DataFrame) -> list[ProcessTransition]:
    if timed.empty:
        return []
    stage_ids = {activity: f"stage-{index}" for index, activity in enumerate(dict.fromkeys(activity_order), start=1)}
    frequency, performance, _, _ = discover_dfg(timed)
    ordered = ordered_events(timed)
    grouped = ordered.groupby("case_id", sort=False)
    edge_rows = pd.DataFrame(
        {
            "case_id": ordered["case_id"].astype(str),
            "source": ordered["activity"].astype(str),
            "target": grouped["activity"].shift(-1),
        }
    ).dropna(subset=["target"])
    case_counts = edge_rows.groupby(["source", "target"], sort=False)["case_id"].nunique()

    result = []
    for (source, target), count in sorted(frequency.items()):
        if source not in stage_ids or target not in stage_ids:
            continue
        result.append(
            ProcessTransition(
                transition_id=f"{stage_ids[source]}-to-{stage_ids[target]}",
                source_stage_id=stage_ids[source],
                target_stage_id=stage_ids[target],
                case_count=int(case_counts.get((source, target), 0)),
                event_count=count,
                median_waiting_seconds=performance[(source, target)]["median"],
            )
        )
    return result
