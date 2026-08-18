import pandas as pd

from process_app.schemas.api_cases import (
    CaseFilterContext,
    CaseFilterOption,
    CaseSummary,
)
from process_app.schemas.api_log_profile import LogColumnMapping
from process_app.schemas.api_logs import SuggestedCaseFilter


def case_work(df: pd.DataFrame, mapping: LogColumnMapping) -> pd.DataFrame:
    case_col = mapping.case_id_column
    activity_col = mapping.activity_column
    timestamp_col = mapping.timestamp_column
    if not case_col or case_col not in df.columns:
        raise ValueError("Missing case id column.")
    if not activity_col or activity_col not in df.columns:
        raise ValueError("Missing activity column.")

    work = df.dropna(subset=[case_col, activity_col]).copy()
    work[case_col] = work[case_col].astype(str)
    work[activity_col] = work[activity_col].astype(str)
    if timestamp_col and timestamp_col in work.columns:
        work["_ts"] = pd.to_datetime(work[timestamp_col], errors="coerce")
        work = work.sort_values([case_col, "_ts"], na_position="last")
    else:
        work["_ts"] = pd.NaT
    return work


def case_summaries(work: pd.DataFrame, mapping: LogColumnMapping) -> list[CaseSummary]:
    grouped = work.groupby(mapping.case_id_column, sort=False)
    rows = grouped.agg(
        event_count=(mapping.activity_column, "size"),
        start=("_ts", "min"),
        end=("_ts", "max"),
        variant=(mapping.activity_column, lambda values: " -> ".join(map(str, values))),
    )
    summaries = [
        CaseSummary(
            case_id=str(case_id),
            event_count=int(row.event_count),
            start_timestamp=iso_or_none(row.start),
            end_timestamp=iso_or_none(row.end),
            duration_seconds=(
                float((row.end - row.start).total_seconds())
                if pd.notna(row.start) and pd.notna(row.end)
                else None
            ),
            variant=str(row.variant),
        )
        for case_id, row in rows.iterrows()
    ]
    return sorted(summaries, key=lambda item: item.case_id)


def case_summary(case_id: str, case_df: pd.DataFrame, mapping: LogColumnMapping) -> CaseSummary:
    activities = [str(value) for value in case_df[mapping.activity_column].tolist()]
    timestamps = case_df["_ts"].dropna()
    start = timestamps.min() if not timestamps.empty else None
    end = timestamps.max() if not timestamps.empty else None
    return CaseSummary(
        case_id=case_id,
        event_count=len(case_df),
        start_timestamp=iso_or_none(start),
        end_timestamp=iso_or_none(end),
        duration_seconds=float((end - start).total_seconds()) if start is not None and end is not None else None,
        variant=" -> ".join(activities),
    )


def case_filter_options(
    cases: list[CaseSummary],
    suggested_filters: list[SuggestedCaseFilter] | None = None,
) -> list[CaseFilterOption]:
    filters = [
        _filter_option("all", "All cases", "Overview", "No case-level filter.", cases, "process_mining_default"),
        _filter_option("performance_slow", "Slow cases", "Performance", "Cases in the slowest 20% by elapsed case duration.", cases, "process_mining_default"),
        _filter_option("behavior_many_events", "Many events", "Behavior", "Cases in the highest 20% by number of events.", cases, "process_mining_default"),
    ]
    for index, suggested in enumerate(suggested_filters or []):
        filters.append(
            _filter_option(
                f"ai_{index}",
                suggested.label,
                suggested.group or "AI suggested",
                suggested.description,
                cases,
                "agent_suggestion",
                suggested_filters,
            )
        )
    return filters


def _filter_option(
    key: str,
    label: str,
    group: str,
    description: str,
    cases: list[CaseSummary],
    source: str,
    suggested_filters: list[SuggestedCaseFilter] | None = None,
) -> CaseFilterOption:
    return CaseFilterOption(
        key=key,
        label=label,
        group=group,
        description=description,
        case_count=len(filter_cases(cases, key, suggested_filters)),
        source=source,
        reference="Case-level filter; selected cases keep their full event sequence.",
    )


def filter_cases(
    cases: list[CaseSummary],
    key: str | None,
    suggested_filters: list[SuggestedCaseFilter] | None = None,
) -> list[CaseSummary]:
    if not key or key == "all":
        return cases
    if key.startswith("ai_"):
        try:
            suggested = (suggested_filters or [])[int(key.removeprefix("ai_"))]
        except (IndexError, ValueError):
            return []
        terms = {term.casefold() for term in suggested.include_terms if term.strip()}
        return [
            case
            for case in cases
            if terms
            and (
                terms <= {item.strip().casefold() for item in case.variant.split(" -> ")}
                if suggested.match == "all"
                else bool(terms & {item.strip().casefold() for item in case.variant.split(" -> ")})
            )
        ]
    if key == "performance_slow":
        durations = sorted(
            (case.duration_seconds for case in cases if case.duration_seconds is not None),
            reverse=True,
        )
        threshold = durations[max(0, min(len(durations) - 1, len(durations) // 5))] if durations else None
        return [case for case in cases if threshold is not None and (case.duration_seconds or 0) >= threshold]
    if key == "behavior_many_events":
        counts = sorted((case.event_count for case in cases), reverse=True)
        threshold = counts[max(0, min(len(counts) - 1, len(counts) // 5))] if counts else None
        return [case for case in cases if threshold is not None and case.event_count >= threshold]
    return []


def apply_case_filter_context(
    work: pd.DataFrame,
    mapping: LogColumnMapping,
    context: CaseFilterContext,
    suggested_filters: list[SuggestedCaseFilter] | None = None,
) -> pd.DataFrame:
    if context.preset in (None, "all") and not context.variants and all(
        value is None
        for value in (
            context.start_time,
            context.end_time,
            context.variant,
            context.min_duration_seconds,
            context.max_duration_seconds,
            context.activity,
            context.attribute_column,
            context.attribute_value,
        )
    ):
        return work

    case_col = mapping.case_id_column
    activity_col = mapping.activity_column
    summaries = case_summaries(work, mapping)
    selected = filter_cases(summaries, context.preset, suggested_filters)
    selected_ids = {case.case_id for case in selected}

    if context.min_duration_seconds is not None:
        selected_ids &= {
            case.case_id for case in summaries
            if case.duration_seconds is not None and case.duration_seconds >= context.min_duration_seconds
        }
    if context.max_duration_seconds is not None:
        selected_ids &= {
            case.case_id for case in summaries
            if case.duration_seconds is not None and case.duration_seconds <= context.max_duration_seconds
        }
    if (
        context.min_duration_seconds is not None
        and context.max_duration_seconds is not None
        and context.min_duration_seconds > context.max_duration_seconds
    ):
        raise ValueError("Minimum duration cannot exceed maximum duration.")
    selected_variants = set(context.variants or ([context.variant] if context.variant else []))
    if selected_variants:
        selected_ids &= {case.case_id for case in summaries if case.variant in selected_variants}
    if context.activity:
        activity = context.activity.casefold()
        matching = work[work[activity_col].astype(str).str.casefold() == activity]
        selected_ids &= set(matching[case_col].astype(str))

    if context.start_time or context.end_time:
        timestamps = pd.to_datetime(work["_ts"], errors="coerce", utc=True)
        if timestamps.isna().all():
            raise ValueError("A parseable timestamp column is required for timeframe filtering.")
        bounds = work.assign(_filter_ts=timestamps).groupby(case_col)["_filter_ts"].agg(["min", "max"])
        start = _parse_filter_time(context.start_time) if context.start_time else None
        end = _parse_filter_time(context.end_time) if context.end_time else None
        if start is not None and end is not None and start > end:
            raise ValueError("Filter start time cannot be after end time.")
        log_start = timestamps.min()
        log_end = timestamps.max()
        if start is not None and start < log_start:
            raise ValueError("Filter start time is before the event log begins.")
        if end is not None and end > log_end:
            raise ValueError("Filter end time is after the event log ends.")
        if context.start_time:
            selected_ids &= {str(case_id) for case_id, row in bounds.iterrows() if row["min"] >= start}
        if context.end_time:
            selected_ids &= {str(case_id) for case_id, row in bounds.iterrows() if row["max"] <= end}

    if bool(context.attribute_column) != bool(context.attribute_value):
        raise ValueError("Attribute column and value must be provided together.")
    if context.attribute_column and context.attribute_value:
        if context.attribute_column not in work.columns:
            raise ValueError(f"Unknown attribute column: {context.attribute_column}")
        value = context.attribute_value.casefold()
        matching = work[work[context.attribute_column].astype(str).str.casefold() == value]
        selected_ids &= set(matching[case_col].astype(str))

    return work[work[case_col].astype(str).isin(selected_ids)].copy()


def _parse_filter_time(value: str) -> pd.Timestamp:
    try:
        return pd.to_datetime(value, utc=True)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid filter timestamp: {value}") from exc


def iso_or_none(value) -> str | None:
    if value is None or pd.isna(value):
        return None
    return value.isoformat() if hasattr(value, "isoformat") else str(value)
