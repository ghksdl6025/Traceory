from pathlib import Path
import re
from typing import Any

import pandas as pd
from pandas.errors import EmptyDataError, ParserError

from process_app.schemas.api_log_profile import (
    LogColumnMapping,
    LogPreviewResponse,
    LogProfileResponse,
    LogValidationIssue,
)
from process_app.schemas.api_cases import (
    CaseDetailResponse,
    CaseEvent,
    CaseFilterContext,
    CaseFilterMetadataResponse,
    CaseFilterValueOption,
    CaseFilterOption,
    CaseListResponse,
    CaseSummary,
    VariantListResponse,
    VariantComparisonResponse,
    VariantComparisonSide,
    VariantSummary,
)
from process_app.schemas.api_logs import SuggestedCaseFilter
from process_app.services.analysis_cache import AnalysisCache
from process_app.services.log_service import LogService


CASE_CANDIDATES = ["case_id", "case:concept:name", "Case ID", "case", "id"]
ACTIVITY_CANDIDATES = ["activity", "activity_name", "concept:name", "Activity", "task"]
TIMESTAMP_CANDIDATES = ["timestamp", "time:timestamp", "Timestamp", "Complete Timestamp", "completeTime"]
RESOURCE_CANDIDATES = ["resource", "org:resource", "Resource", "user", "assignee", "owner"]


class LogProfileService:
    def __init__(self, log_service: LogService | None = None, cache: AnalysisCache | None = None) -> None:
        self.log_service = log_service or LogService()
        self.cache = cache or AnalysisCache()

    def preview(self, log_id: str, limit: int = 20) -> LogPreviewResponse | None:
        log = self.log_service.get_log(log_id)
        if log is None:
            return None
        limit = max(1, min(limit, 100))
        df = _read_csv(Path(log.stored_path))
        return LogPreviewResponse(
            log_id=log_id,
            columns=list(df.columns),
            rows=df.head(limit).fillna("").to_dict(orient="records"),
            row_count=len(df),
            preview_limit=limit,
        )

    def profile(self, log_id: str) -> LogProfileResponse | None:
        log = self.log_service.get_log(log_id)
        if log is None:
            return None

        cached = self.cache.get(log, "profile", {}, LogProfileResponse)
        if cached is not None:
            return cached

        df = _read_csv(Path(log.stored_path))
        mapping = log.column_mapping or _detect_mapping(list(df.columns))
        issues = _validate(df, mapping)
        valid = not any(issue.severity == "error" for issue in issues)
        suggested_kpis = log.process_context.suggested_kpis if log.process_context else []
        stats = _profile_stats(df, mapping, suggested_kpis) if valid else {}

        result = LogProfileResponse(
            log_id=log_id,
            detected_format=log.detected_format,
            row_count=len(df),
            column_count=len(df.columns),
            columns=list(df.columns),
            detected_mapping=mapping,
            validation_issues=issues,
            event_count=len(df),
            **stats,
        )
        return self.cache.set(log, "profile", {}, result)

    def save_mapping(self, log_id: str, mapping: LogColumnMapping):
        return self.log_service.save_column_mapping(log_id, mapping)

    def cases(
        self,
        log_id: str,
        limit: int = 50,
        offset: int = 0,
        filter_key: str | None = None,
        filter_context: CaseFilterContext | None = None,
    ) -> CaseListResponse | None:
        log = self.log_service.get_log(log_id)
        if log is None:
            return None
        context = filter_context or CaseFilterContext(preset=filter_key)
        cache_parameters = {
            "limit": limit,
            "offset": offset,
            "filter_context": context.model_dump(mode="json"),
        }
        cached = self.cache.get(log, "cases", cache_parameters, CaseListResponse)
        if cached is not None:
            return cached
        df = _read_csv(Path(log.stored_path))
        mapping = log.column_mapping or _detect_mapping(list(df.columns))
        work = _case_work(df, mapping)
        summaries = _case_summaries(work, mapping)
        suggested_filters = log.process_context.suggested_case_filters if log.process_context else []
        filters = _case_filter_options(summaries, suggested_filters)
        filtered_work = _apply_case_filter_context(work, mapping, context, suggested_filters)
        filtered = _case_summaries(filtered_work, mapping)
        result = CaseListResponse(
            log_id=log_id,
            total_cases=len(summaries),
            filtered_cases=len(filtered),
            limit=limit,
            offset=offset,
            selected_filter_key=context.preset,
            filter_context=context,
            mapping=mapping,
            available_filters=filters,
            cases=filtered[offset:offset + limit],
        )
        return self.cache.set(log, "cases", cache_parameters, result)

    def case_detail(self, log_id: str, case_id: str) -> CaseDetailResponse | None:
        log = self.log_service.get_log(log_id)
        if log is None:
            return None
        df = _read_csv(Path(log.stored_path))
        mapping = log.column_mapping or _detect_mapping(list(df.columns))
        work = _case_work(df, mapping)
        case_df = work[work[mapping.case_id_column].astype(str) == case_id]
        if case_df.empty:
            return None
        summary = _case_summary(case_id, case_df, mapping)
        events = [
            CaseEvent(
                activity=str(row[mapping.activity_column]),
                timestamp=_iso_or_none(row.get("_ts")),
                attributes={
                    key: value
                    for key, value in row.items()
                    if key != "_ts" and pd.notna(value)
                },
            )
            for row in case_df.to_dict(orient="records")
        ]
        return CaseDetailResponse(**summary.model_dump(mode="json"), log_id=log_id, events=events)

    def variants(
        self,
        log_id: str,
        limit: int = 20,
        offset: int = 0,
        filter_context: CaseFilterContext | None = None,
    ) -> VariantListResponse | None:
        log = self.log_service.get_log(log_id)
        if log is None:
            return None
        cache_parameters = {
            "limit": limit,
            "offset": offset,
            "filter_context": filter_context.model_dump(mode="json") if filter_context else None,
        }
        cached = self.cache.get(log, "variants", cache_parameters, VariantListResponse)
        if cached is not None:
            return cached
        df = _read_csv(Path(log.stored_path))
        mapping = log.column_mapping or _detect_mapping(list(df.columns))
        work = _case_work(df, mapping)
        if filter_context:
            suggested_filters = log.process_context.suggested_case_filters if log.process_context else []
            work = _apply_case_filter_context(work, mapping, filter_context, suggested_filters)
        summaries = _case_summaries(work, mapping)
        variants = _variant_summaries(summaries)
        total_cases = len(summaries)
        result = VariantListResponse(
            log_id=log_id,
            total_variants=len(variants),
            total_cases=total_cases,
            limit=limit,
            offset=offset,
            variants=variants[offset:offset + limit],
        )
        return self.cache.set(log, "variants", cache_parameters, result)

    def filtered_events(
        self,
        log_id: str,
        filter_context: CaseFilterContext,
    ) -> tuple[pd.DataFrame, LogColumnMapping] | None:
        log = self.log_service.get_log(log_id)
        if log is None:
            return None
        df = _read_csv(Path(log.stored_path))
        mapping = log.column_mapping or _detect_mapping(list(df.columns))
        work = _case_work(df, mapping)
        suggested_filters = log.process_context.suggested_case_filters if log.process_context else []
        return _apply_case_filter_context(work, mapping, filter_context, suggested_filters), mapping

    def filter_metadata(
        self,
        log_id: str,
        attribute_column: str | None = None,
        value_query: str | None = None,
        value_limit: int = 100,
    ) -> CaseFilterMetadataResponse | None:
        log = self.log_service.get_log(log_id)
        if log is None:
            return None
        df = _read_csv(Path(log.stored_path))
        mapping = log.column_mapping or _detect_mapping(list(df.columns))
        work = _case_work(df, mapping)
        summaries = _case_summaries(work, mapping)
        durations = pd.Series([
            case.duration_seconds for case in summaries if case.duration_seconds is not None
        ], dtype="float64")
        activity_counts = work.groupby(mapping.activity_column)[mapping.case_id_column].nunique()
        variants = _variant_summaries(summaries)
        excluded = {
            mapping.case_id_column,
            mapping.activity_column,
            mapping.timestamp_column,
            "_ts",
        }
        attribute_columns = [column for column in df.columns if column not in excluded]
        attribute_values: list[CaseFilterValueOption] = []
        if attribute_column:
            if attribute_column not in attribute_columns:
                raise ValueError(f"Unknown filter attribute: {attribute_column}")
            values = work.dropna(subset=[attribute_column]).copy()
            values[attribute_column] = values[attribute_column].astype(str)
            if value_query:
                values = values[
                    values[attribute_column].str.contains(
                        re.escape(value_query),
                        case=False,
                        na=False,
                    )
                ]
            counts = (
                values.groupby(attribute_column)[mapping.case_id_column]
                .nunique()
                .sort_values(ascending=False)
                .head(value_limit)
            )
            attribute_values = [
                CaseFilterValueOption(value=str(value), case_count=int(count))
                for value, count in counts.items()
            ]

        timestamps = work["_ts"].dropna()
        return CaseFilterMetadataResponse(
            log_id=log_id,
            time_start=_iso_or_none(timestamps.min()) if not timestamps.empty else None,
            time_end=_iso_or_none(timestamps.max()) if not timestamps.empty else None,
            duration_min_seconds=float(durations.min()) if not durations.empty else None,
            duration_max_seconds=float(durations.max()) if not durations.empty else None,
            duration_p50_seconds=float(durations.quantile(0.5)) if not durations.empty else None,
            duration_p80_seconds=float(durations.quantile(0.8)) if not durations.empty else None,
            duration_p95_seconds=float(durations.quantile(0.95)) if not durations.empty else None,
            activities=[
                CaseFilterValueOption(value=str(value), case_count=int(count))
                for value, count in activity_counts.sort_values(ascending=False).items()
            ],
            variants=[
                CaseFilterValueOption(
                    value=" -> ".join(item.activity_sequence),
                    case_count=item.case_count,
                )
                for item in variants[:100]
            ],
            attribute_columns=attribute_columns,
            selected_attribute=attribute_column,
            attribute_values=attribute_values,
        )

    def compare_variants(
        self,
        log_id: str,
        left_variant: str,
        right_variant: str,
    ) -> VariantComparisonResponse | None:
        log = self.log_service.get_log(log_id)
        if log is None:
            return None
        df = _read_csv(Path(log.stored_path))
        mapping = log.column_mapping or _detect_mapping(list(df.columns))
        summaries = _case_summaries(_case_work(df, mapping), mapping)
        left_cases = [case for case in summaries if case.variant == left_variant]
        right_cases = [case for case in summaries if case.variant == right_variant]
        if not left_cases or not right_cases:
            raise ValueError("Both selected variants must exist in the event log.")
        total = len(summaries)
        left = _variant_comparison_side(left_variant, left_cases, total)
        right = _variant_comparison_side(right_variant, right_cases, total)
        left_activities = set(left.activity_sequence)
        right_activities = set(right.activity_sequence)
        left_transitions = _sequence_transitions(left.activity_sequence)
        right_transitions = _sequence_transitions(right.activity_sequence)
        duration_difference = None
        if left.average_duration_seconds is not None and right.average_duration_seconds is not None:
            duration_difference = left.average_duration_seconds - right.average_duration_seconds
        return VariantComparisonResponse(
            log_id=log_id,
            left=left,
            right=right,
            common_activities=sorted(left_activities & right_activities),
            left_only_activities=sorted(left_activities - right_activities),
            right_only_activities=sorted(right_activities - left_activities),
            common_transitions=sorted(left_transitions & right_transitions),
            left_only_transitions=sorted(left_transitions - right_transitions),
            right_only_transitions=sorted(right_transitions - left_transitions),
            average_duration_difference_seconds=duration_difference,
        )


def _read_csv(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path, on_bad_lines="error")
    except UnicodeDecodeError as exc:
        raise ValueError("Could not decode CSV as UTF-8.") from exc
    except EmptyDataError as exc:
        raise ValueError("CSV file is empty or has no columns.") from exc
    except ParserError as exc:
        raise ValueError(f"Malformed CSV: {exc}") from exc
    except Exception as exc:
        raise ValueError(f"Could not parse CSV: {exc}") from exc


def _detect_mapping(columns: list[str]) -> LogColumnMapping:
    return LogColumnMapping(
        case_id_column=_first(columns, CASE_CANDIDATES),
        activity_column=_first(columns, ACTIVITY_CANDIDATES),
        timestamp_column=_first(columns, TIMESTAMP_CANDIDATES),
        resource_column=_first(columns, RESOURCE_CANDIDATES),
    )


def _first(columns: list[str], candidates: list[str]) -> str | None:
    by_lower = {_column_key(column): column for column in columns}
    for candidate in candidates:
        key = _column_key(candidate)
        if key in by_lower:
            return by_lower[key]
    return None


def _column_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _validate(df: pd.DataFrame, mapping: LogColumnMapping) -> list[LogValidationIssue]:
    issues: list[LogValidationIssue] = []
    required = {
        "missing_case_column": mapping.case_id_column,
        "missing_activity_column": mapping.activity_column,
        "missing_timestamp_column": mapping.timestamp_column,
    }
    for code, column in required.items():
        if not column or column not in df.columns:
            issues.append(LogValidationIssue(severity="error", code=code, message=code.replace("_", " ")))
            continue
        if df[column].isna().all():
            issues.append(LogValidationIssue(severity="error", code="empty_required_column", message="Required column is fully empty.", column=column))
        elif df[column].isna().any():
            issues.append(LogValidationIssue(severity="warning", code="missing_values", message="Required column contains missing values.", column=column))

    if mapping.timestamp_column in df.columns:
        parsed = pd.to_datetime(df[mapping.timestamp_column], errors="coerce")
        if parsed.isna().all():
            issues.append(LogValidationIssue(severity="error", code="timestamp_not_parseable", message="Timestamp column could not be parsed.", column=mapping.timestamp_column))
        elif parsed.isna().any():
            issues.append(LogValidationIssue(severity="warning", code="timestamp_missing_or_invalid", message="Some timestamps could not be parsed.", column=mapping.timestamp_column))

    if df.duplicated().any():
        issues.append(LogValidationIssue(severity="warning", code="duplicate_rows", message="Duplicate rows detected."))
    if len(df) < 2:
        issues.append(LogValidationIssue(severity="warning", code="too_few_events", message="Very few events found."))
    if mapping.case_id_column in df.columns and df[mapping.case_id_column].nunique(dropna=True) < 2:
        issues.append(LogValidationIssue(severity="warning", code="too_few_cases", message="Very few cases found."))
    return issues


def _profile_stats(
    df: pd.DataFrame,
    mapping: LogColumnMapping,
    suggested_kpis: list[str] | None = None,
) -> dict[str, Any]:
    case_col = mapping.case_id_column
    activity_col = mapping.activity_column
    timestamp_col = mapping.timestamp_column
    work = df.copy()
    work["_ts"] = pd.to_datetime(work[timestamp_col], errors="coerce")
    work = work.dropna(subset=[case_col, activity_col, "_ts"]).sort_values([case_col, "_ts"])

    activities = sorted(str(value) for value in work[activity_col].dropna().unique())
    grouped = work.groupby(case_col)
    starts = grouped[activity_col].first().value_counts().head(10)
    ends = grouped[activity_col].last().value_counts().head(10)
    variants = grouped[activity_col].apply(lambda values: " -> ".join(map(str, values))).value_counts().head(10)
    durations = (grouped["_ts"].max() - grouped["_ts"].min()).dt.total_seconds()
    bottlenecks = _transition_waits(work, case_col, activity_col)
    cases = _case_summaries(work, mapping)

    return {
        "case_count": int(work[case_col].nunique()),
        "activity_count": len(activities),
        "activities": activities,
        "time_range": {
            "start": work["_ts"].min().isoformat() if not work.empty else None,
            "end": work["_ts"].max().isoformat() if not work.empty else None,
        },
        "top_activities": _counts(work[activity_col].value_counts().head(10)),
        "top_start_activities": _counts(starts),
        "top_end_activities": _counts(ends),
        "top_variants": [{"variant": key, "count": int(value)} for key, value in variants.items()],
        "average_case_duration_seconds": float(durations.mean()) if not durations.empty else None,
        "median_case_duration_seconds": float(durations.median()) if not durations.empty else None,
        "simple_bottleneck_candidates": bottlenecks,
        "domain_kpis": _domain_kpis(suggested_kpis or [], cases, bottlenecks, durations),
    }


def _counts(series) -> list[dict[str, Any]]:
    return [{"name": str(key), "count": int(value)} for key, value in series.items()]


def _transition_waits(df: pd.DataFrame, case_col: str, activity_col: str) -> list[dict[str, Any]]:
    rows = []
    for _case_id, case_df in df.groupby(case_col):
        events = case_df.sort_values("_ts").to_dict(orient="records")
        for current, nxt in zip(events, events[1:]):
            rows.append({
                "transition": f"{current[activity_col]} -> {nxt[activity_col]}",
                "waiting_seconds": (nxt["_ts"] - current["_ts"]).total_seconds(),
            })
    if not rows:
        return []
    waits = pd.DataFrame(rows)
    result = waits.groupby("transition")["waiting_seconds"].mean().sort_values(ascending=False).head(10)
    return [{"transition": key, "average_waiting_seconds": float(value)} for key, value in result.items()]


def _domain_kpis(
    suggested_kpis: list[str],
    cases: list[CaseSummary],
    bottlenecks: list[dict[str, Any]],
    durations: pd.Series,
) -> list[dict[str, str]]:
    total_cases = len(cases)
    if not total_cases:
        return []

    result: list[dict[str, str]] = []
    for label in suggested_kpis:
        key = label.lower()
        before = len(result)
        if "approval rate" in key:
            count = _count_cases(cases, includes=["approve", "approved"], excludes=["reject", "rejected"])
            result.append(_percent_kpi(label, count, total_cases, "Approved cases divided by total cases."))
        elif "rework" in key or "return-to-applicant" in key:
            count = _count_cases(cases, includes=["return", "updated", "rework"])
            result.append(_percent_kpi(label, count, total_cases, "Cases whose path contains return/update/rework-like activity names."))
        elif "risk" in key and "waiting" in key:
            risk_wait = next(
                (row for row in bottlenecks if "risk" in str(row.get("transition", "")).lower()),
                None,
            )
            if risk_wait:
                result.append({
                    "label": label,
                    "value": _format_duration(float(risk_wait["average_waiting_seconds"])),
                    "reference": f"Average waiting time from bottleneck candidate '{risk_wait['transition']}'.",
                    "source": "backend",
                })
        elif any(term in key for term in ["cycle time", "order-to-ship", "invoice-to-payment"]):
            if not durations.empty:
                result.append({
                    "label": label,
                    "value": _format_duration(float(durations.mean())),
                    "reference": "Average case duration from the uploaded event log.",
                    "source": "backend",
                })
        if len(result) == before:
            kpi = _temporary_domain_kpi(label, cases, durations)
            if kpi is not None:
                result.append(kpi)
    return result


def _temporary_domain_kpi(
    label: str,
    cases: list[CaseSummary],
    durations: pd.Series,
) -> dict[str, str] | None:
    key = label.lower()
    terms = _kpi_terms(key)
    matched = [
        case for case in cases
        if terms and any(term in case.variant.lower() for term in terms)
    ]
    if any(term in key for term in ["rate", "share", "percent", "percentage", "handoff"]):
        count = len(matched)
        return {
            "label": label,
            "value": f"{(count / len(cases) * 100):.1f}%",
            "reference": f"Temporary KPI function: cases matching {terms or ['no terms']} divided by total cases. {count:,} of {len(cases):,} cases matched.",
            "source": "temporary_function",
        }

    if "time" in key or "duration" in key:
        matched_durations = [
            case.duration_seconds for case in matched
            if case.duration_seconds is not None
        ]
        if matched_durations:
            return {
                "label": label,
                "value": _format_duration(sum(matched_durations) / len(matched_durations)),
                "reference": f"Temporary KPI function: average case duration for cases matching {terms}.",
                "source": "temporary_function",
            }
        if not durations.empty:
            return {
                "label": label,
                "value": _format_duration(float(durations.mean())),
                "reference": "Temporary KPI function: average case duration; no label-specific matching cases found.",
                "source": "temporary_function",
            }

    return None


def _kpi_terms(label: str) -> list[str]:
    stopwords = {
        "rate", "cycle", "time", "duration", "average", "avg", "case", "cases",
        "to", "from", "of", "the", "and", "or", "kpi", "handoff",
    }
    return [
        token
        for token in re.findall(r"[a-z0-9]+", label)
        if len(token) > 2 and token not in stopwords
    ]


def _count_cases(
    cases: list[CaseSummary],
    includes: list[str],
    excludes: list[str] | None = None,
) -> int:
    excluded = excludes or []
    count = 0
    for case in cases:
        text = case.variant.lower()
        if any(term in text for term in includes) and not any(term in text for term in excluded):
            count += 1
    return count


def _percent_kpi(label: str, count: int, total: int, reference: str) -> dict[str, str]:
    return {
        "label": label,
        "value": f"{(count / total * 100):.1f}%",
        "reference": f"{reference} {count:,} of {total:,} cases matched.",
        "source": "backend",
    }


def _format_duration(seconds: float) -> str:
    if seconds < 172800:
        return f"{seconds / 3600:.1f}h"
    return f"{seconds / 86400:.1f}d"


def _case_work(df: pd.DataFrame, mapping: LogColumnMapping) -> pd.DataFrame:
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


def _case_summaries(work: pd.DataFrame, mapping: LogColumnMapping) -> list[CaseSummary]:
    summaries = [
        _case_summary(str(case_id), case_df, mapping)
        for case_id, case_df in work.groupby(mapping.case_id_column, sort=False)
    ]
    return sorted(summaries, key=lambda item: item.case_id)


def _case_summary(case_id: str, case_df: pd.DataFrame, mapping: LogColumnMapping) -> CaseSummary:
    activities = [str(value) for value in case_df[mapping.activity_column].tolist()]
    timestamps = case_df["_ts"].dropna()
    start = timestamps.min() if not timestamps.empty else None
    end = timestamps.max() if not timestamps.empty else None
    return CaseSummary(
        case_id=case_id,
        event_count=len(case_df),
        start_timestamp=_iso_or_none(start),
        end_timestamp=_iso_or_none(end),
        duration_seconds=float((end - start).total_seconds()) if start is not None and end is not None else None,
        variant=" -> ".join(activities),
    )


def _case_filter_options(
    cases: list[CaseSummary],
    suggested_filters: list[SuggestedCaseFilter] | None = None,
) -> list[CaseFilterOption]:
    filters = [
        _filter_option("all", "All cases", "Overview", "No case-level filter.", cases, "process_mining_default"),
        _filter_option("outcome_approved", "Approved", "Outcome", "Cases whose path contains approval but not rejection.", cases, "agent_suggestion"),
        _filter_option("outcome_rejected", "Rejected", "Outcome", "Cases whose path contains rejection.", cases, "agent_suggestion"),
        _filter_option("rework_return", "Returned / reworked", "Rework", "Cases with return, update, or rework-like steps.", cases, "agent_suggestion"),
        _filter_option("path_risk", "Risk assessment", "Path contains", "Cases that include risk assessment steps.", cases, "agent_suggestion"),
        _filter_option("path_credit", "Credit check", "Path contains", "Cases that include credit check steps.", cases, "agent_suggestion"),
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
        case_count=len(_filter_cases(cases, key, suggested_filters)),
        source=source,
        reference="Case-level filter; selected cases keep their full event sequence.",
    )


def _filter_cases(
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
        terms = [term.lower() for term in suggested.include_terms if term.strip()]
        return [case for case in cases if terms and any(term in case.variant.lower() for term in terms)]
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

    def text(case: CaseSummary) -> str:
        return case.variant.lower()

    checks = {
        "outcome_approved": lambda case: "approve" in text(case) and "reject" not in text(case),
        "outcome_rejected": lambda case: "reject" in text(case),
        "rework_return": lambda case: any(term in text(case) for term in ["return", "updated", "rework"]),
        "path_risk": lambda case: "risk" in text(case),
        "path_credit": lambda case: "credit" in text(case),
    }
    check = checks.get(key)
    return [case for case in cases if check and check(case)]


def _apply_case_filter_context(
    work: pd.DataFrame,
    mapping: LogColumnMapping,
    context: CaseFilterContext,
    suggested_filters: list[SuggestedCaseFilter] | None = None,
) -> pd.DataFrame:
    case_col = mapping.case_id_column
    activity_col = mapping.activity_column
    summaries = _case_summaries(work, mapping)
    selected = _filter_cases(summaries, context.preset, suggested_filters)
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
    if context.variant:
        selected_ids &= {case.case_id for case in summaries if case.variant == context.variant}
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
        matching = work[
            work[context.attribute_column].astype(str).str.casefold() == value
        ]
        selected_ids &= set(matching[case_col].astype(str))

    return work[work[case_col].astype(str).isin(selected_ids)].copy()


def _parse_filter_time(value: str) -> pd.Timestamp:
    try:
        return pd.to_datetime(value, utc=True)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid filter timestamp: {value}") from exc


def _variant_summaries(cases: list[CaseSummary]) -> list[VariantSummary]:
    total = len(cases)
    grouped: dict[str, list[CaseSummary]] = {}
    for case in cases:
        grouped.setdefault(case.variant, []).append(case)
    variants = []
    for index, (variant, items) in enumerate(grouped.items(), start=1):
        durations = [item.duration_seconds for item in items if item.duration_seconds is not None]
        variants.append(VariantSummary(
            variant_id=f"variant_{index}",
            activity_sequence=variant.split(" -> ") if variant else [],
            case_count=len(items),
            percentage=(len(items) / total * 100) if total else 0,
            average_duration_seconds=(sum(durations) / len(durations)) if durations else None,
        ))
    return sorted(variants, key=lambda item: (-item.case_count, item.variant_id))


def _variant_comparison_side(
    variant: str,
    cases: list[CaseSummary],
    total_cases: int,
) -> VariantComparisonSide:
    durations = pd.Series([
        case.duration_seconds for case in cases if case.duration_seconds is not None
    ], dtype="float64")
    return VariantComparisonSide(
        variant=variant,
        activity_sequence=variant.split(" -> ") if variant else [],
        case_count=len(cases),
        percentage=(len(cases) / total_cases * 100) if total_cases else 0,
        average_duration_seconds=float(durations.mean()) if not durations.empty else None,
        median_duration_seconds=float(durations.median()) if not durations.empty else None,
    )


def _sequence_transitions(sequence: list[str]) -> set[str]:
    return {f"{source} -> {target}" for source, target in zip(sequence, sequence[1:])}


def _iso_or_none(value) -> str | None:
    if value is None or pd.isna(value):
        return None
    return value.isoformat() if hasattr(value, "isoformat") else str(value)
