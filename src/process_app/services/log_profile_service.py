from pathlib import Path
import re
from typing import Any

import pandas as pd

from process_app.schemas.api_log_profile import (
    LogColumnMapping,
    LogInputDiagnosis,
    MilestoneEventPreview,
    MilestonePreviewRequest,
    MilestonePreviewResponse,
    LogPreviewResponse,
    LogProfileResponse,
    LogValidationIssue,
    SourceFieldProfile,
    SourceProfile,
    SourceRowResponse,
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
from process_app.schemas.api_logs import SuggestedCaseFilter, SuggestedKpiDefinition
from process_app.services.analysis_cache import AnalysisCache
from process_app.services.log_service import LogService, detect_case_column, detect_resource_column


ACTIVITY_CANDIDATES = ["activity", "activity_name", "concept:name", "Activity", "task"]
TIMESTAMP_CANDIDATES = ["timestamp", "time:timestamp", "Timestamp", "Complete Timestamp", "completeTime"]


class LogProfileService:
    def __init__(self, log_service: LogService | None = None, cache: AnalysisCache | None = None) -> None:
        self.log_service = log_service or LogService()
        self.cache = cache or AnalysisCache()

    def preview(self, log_id: str, limit: int = 20) -> LogPreviewResponse | None:
        log = self.log_service.get_log(log_id)
        if log is None:
            return None
        limit = max(1, min(limit, 100))
        df = self.log_service.read_frame(log)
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

        cache_parameters = {"validation_version": "4"}
        cached = self.cache.get(log, "profile", cache_parameters, LogProfileResponse)
        if cached is not None:
            return cached

        df = self.log_service.read_frame(log)
        mapping = log.column_mapping or detect_log_mapping(list(df.columns))
        issues = _validate(df, mapping, log.source_row_offset)
        diagnosis = _diagnose_input(df, mapping, issues)
        valid = not any(issue.severity == "error" for issue in issues)
        kpi_definitions = (
            log.process_context.suggested_kpi_definitions if log.process_context else []
        )
        stats = _profile_stats(df, mapping, kpi_definitions) if valid else {}

        result = LogProfileResponse(
            log_id=log_id,
            detected_format=log.detected_format,
            row_count=len(df),
            column_count=len(df.columns),
            columns=list(df.columns),
            detected_mapping=mapping,
            input_diagnosis=diagnosis,
            validation_issues=issues,
            event_count=len(df),
            source_profile=_source_profile(df, mapping, log.original_filename),
            **stats,
        )
        return self.cache.set(log, "profile", cache_parameters, result)

    def save_mapping(self, log_id: str, mapping: LogColumnMapping):
        return self.log_service.save_column_mapping(log_id, mapping)

    def milestone_preview(
        self,
        log_id: str,
        request: MilestonePreviewRequest,
        limit: int | None = 20,
    ) -> MilestonePreviewResponse | None:
        log = self.log_service.get_log(log_id)
        if log is None:
            return None
        df = self.log_service.read_frame(log)
        mapping = log.column_mapping or detect_log_mapping(list(df.columns))
        diagnosis = _diagnose_input(df, mapping, _validate(df, mapping))
        case_column = request.case_id_column or diagnosis.candidate_case_id_column
        milestone_columns = request.milestone_columns or diagnosis.candidate_milestone_columns
        if not case_column or case_column not in df.columns:
            raise ValueError("Select a valid business object ID column.")
        if len(milestone_columns) < 2:
            raise ValueError("Select at least two milestone timestamp columns.")
        unknown = [column for column in milestone_columns if column not in df.columns]
        if unknown:
            raise ValueError(f"Unknown milestone columns: {', '.join(unknown)}")
        if case_column in milestone_columns:
            raise ValueError("The business object ID cannot also be a milestone column.")

        activity_names = {
            column: request.activity_names.get(column) or _activity_name(column)
            for column in milestone_columns
        }
        attribute_columns = [
            str(column)
            for column in df.columns
            if column != case_column and column not in milestone_columns
        ]
        warnings = _milestone_warnings(df, case_column, milestone_columns)
        events: list[MilestoneEventPreview] = []
        for row_index, row in df.iterrows():
            case_value = row.get(case_column)
            if pd.isna(case_value):
                continue
            attributes = {
                column: value
                for column in attribute_columns
                if pd.notna(value := row.get(column))
            }
            row_events: list[MilestoneEventPreview] = []
            for column in milestone_columns:
                raw_timestamp = row.get(column)
                if pd.isna(raw_timestamp):
                    continue
                timestamp = pd.to_datetime(raw_timestamp, errors="coerce")
                if pd.isna(timestamp):
                    continue
                row_events.append(
                    MilestoneEventPreview(
                        case_id=str(case_value),
                        activity=activity_names[column],
                        timestamp=timestamp.isoformat(),
                        source_row_number=int(row_index) + log.source_row_offset,
                        source_column=column,
                        attributes=attributes,
                    )
                )
            events.extend(sorted(row_events, key=lambda event: event.timestamp))

        return MilestonePreviewResponse(
            log_id=log_id,
            case_id_column=case_column,
            milestone_columns=milestone_columns,
            activity_names=activity_names,
            preserved_attribute_columns=attribute_columns,
            case_count=len({event.case_id for event in events}),
            event_count=len(events),
            preview_events=events if limit is None else events[:max(1, min(limit, 100))],
            warnings=warnings,
        )

    def confirm_milestone_conversion(
        self,
        log_id: str,
        request: MilestonePreviewRequest,
    ):
        source = self.log_service.get_log(log_id)
        if source is None:
            return None
        conversion = self.milestone_preview(log_id, request, limit=None)
        if conversion is None or not conversion.preview_events:
            raise ValueError("The selected milestones did not produce any valid events.")

        rows: list[dict[str, Any]] = []
        protected = {"case_id", "activity", "timestamp", "source_row_number", "source_column"}
        for event in conversion.preview_events:
            row = {
                "case_id": event.case_id,
                "activity": event.activity,
                "timestamp": event.timestamp,
                "source_row_number": event.source_row_number,
                "source_column": event.source_column,
            }
            row.update({
                key if key not in protected else f"source_{key}": value
                for key, value in event.attributes.items()
            })
            rows.append(row)
        content = pd.DataFrame(rows).to_csv(index=False).encode("utf-8")
        filename = f"{Path(source.original_filename).stem}_event_log.csv"
        converted = self.log_service.save_generated_event_log(
            source_log_id=log_id,
            filename=filename,
            content=content,
            warnings=conversion.warnings,
        )
        self.log_service.save_milestone_mapping(log_id, request)
        return converted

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
        df = self.log_service.read_frame(log)
        mapping = log.column_mapping or detect_log_mapping(list(df.columns))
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
        df = self.log_service.read_frame(log)
        mapping = log.column_mapping or detect_log_mapping(list(df.columns))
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

    def source_row(
        self, log_id: str, source_row_number: int
    ) -> SourceRowResponse | None:
        """Resolve one stored source row without accepting a client file path."""
        log = self.log_service.get_log(log_id)
        if log is None:
            return None
        if source_row_number < log.source_row_offset:
            raise ValueError(f"Source row numbers start at {log.source_row_offset} for this file.")
        frame = self.log_service.read_frame(log)
        row_index = source_row_number - log.source_row_offset
        if row_index >= len(frame):
            return None
        row = frame.iloc[row_index]
        return SourceRowResponse(
            log_id=log_id,
            filename=log.original_filename,
            source_row_number=source_row_number,
            values={
                str(column): _source_value(value)
                for column, value in row.items()
                if pd.notna(value)
            },
        )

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
        df = self.log_service.read_frame(log)
        mapping = log.column_mapping or detect_log_mapping(list(df.columns))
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
        df = self.log_service.read_frame(log)
        mapping = log.column_mapping or detect_log_mapping(list(df.columns))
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
        df = self.log_service.read_frame(log)
        mapping = log.column_mapping or detect_log_mapping(list(df.columns))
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
        df = self.log_service.read_frame(log)
        mapping = log.column_mapping or detect_log_mapping(list(df.columns))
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


def detect_log_mapping(columns: list[str]) -> LogColumnMapping:
    return LogColumnMapping(
        case_id_column=detect_case_column(columns),
        activity_column=_first(columns, ACTIVITY_CANDIDATES),
        timestamp_column=_first(columns, TIMESTAMP_CANDIDATES),
        resource_column=detect_resource_column(columns),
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


def _validate(df: pd.DataFrame, mapping: LogColumnMapping, source_row_offset: int = 2) -> list[LogValidationIssue]:
    issues: list[LogValidationIssue] = []
    required = {
        "missing_case_column": mapping.case_id_column,
        "missing_activity_column": mapping.activity_column,
        "missing_timestamp_column": mapping.timestamp_column,
    }
    for code, column in required.items():
        if not column or column not in df.columns:
            role = {
                "missing_case_column": "work item identifier",
                "missing_activity_column": "what happened",
                "missing_timestamp_column": "when it happened",
            }[code]
            issues.append(LogValidationIssue(
                severity="error",
                code=code,
                message=f"Choose the column that records the {role}.",
                observed=f"Traceory could not identify a {role} column.",
                impact="The work sequence cannot be reconstructed until this role is confirmed.",
                recovery_action="Return to import step 3 and choose the matching column.",
            ))
            continue
        if df[column].isna().all():
            issues.append(LogValidationIssue(severity="error", code="empty_required_column", message="This required column is empty.", column=column, observed=f"{column} has no recorded values.", impact="Traceory cannot reconstruct the work sequence from an empty required column.", recovery_action="Choose another column or upload a corrected file.", source_row_numbers=list(range(source_row_offset, source_row_offset + min(len(df), 5)))))
        elif df[column].isna().any():
            rows = [int(index) + source_row_offset for index in df.index[df[column].isna()][:5]]
            issues.append(LogValidationIssue(severity="warning", code="missing_values", message="Some required values are blank.", column=column, observed=f"{column} is blank in {int(df[column].isna().sum())} rows.", impact="Those rows may be excluded, so totals and routes can be incomplete.", recovery_action="Review the listed rows and upload a corrected file if they should be included.", source_row_numbers=rows))

    if mapping.timestamp_column in df.columns:
        parsed = pd.to_datetime(df[mapping.timestamp_column], errors="coerce")
        if parsed.isna().all():
            issues.append(LogValidationIssue(severity="error", code="timestamp_not_parseable", message="Dates could not be read.", column=mapping.timestamp_column, observed=f"No value in {mapping.timestamp_column} could be read as a date and time.", impact="Waiting times and event order cannot be calculated.", recovery_action="Choose the correct date column or upload a file with consistent dates.", source_row_numbers=list(range(source_row_offset, source_row_offset + min(len(df), 5)))))
        elif parsed.isna().any():
            rows = [int(index) + source_row_offset for index in df.index[parsed.isna()][:5]]
            issues.append(LogValidationIssue(severity="warning", code="timestamp_missing_or_invalid", message="Some dates could not be read.", column=mapping.timestamp_column, observed=f"{int(parsed.isna().sum())} dates in {mapping.timestamp_column} are blank or invalid.", impact="Those rows are excluded from waiting-time calculations.", recovery_action="Review the listed rows and upload a corrected file if their timing matters.", source_row_numbers=rows))

    if df.duplicated().any():
        rows = [int(index) + source_row_offset for index in df.index[df.duplicated(keep=False)][:5]]
        issues.append(LogValidationIssue(severity="warning", code="duplicate_rows", message="Repeated source rows were found.", observed=f"{int(df.duplicated(keep=False).sum())} rows have an identical copy.", impact="Counts may be higher than the source work actually performed.", recovery_action="Check whether these are valid repeated records; otherwise remove them in the source and re-upload.", source_row_numbers=rows))
    if len(df) < 2:
        issues.append(LogValidationIssue(severity="warning", code="too_few_events", message="Very few events found."))
    if mapping.case_id_column in df.columns and df[mapping.case_id_column].nunique(dropna=True) < 2:
        issues.append(LogValidationIssue(severity="warning", code="too_few_cases", message="Very few cases found."))
    return issues


def _diagnose_input(
    df: pd.DataFrame,
    mapping: LogColumnMapping,
    issues: list[LogValidationIssue],
) -> LogInputDiagnosis:
    required_columns = (
        mapping.case_id_column,
        mapping.activity_column,
        mapping.timestamp_column,
    )
    if all(column and column in df.columns for column in required_columns):
        has_errors = any(issue.severity == "error" for issue in issues)
        return LogInputDiagnosis(
            input_type="event_log",
            readiness="needs_confirmation" if has_errors else "ready",
            can_reconstruct_history=not has_errors,
            message=(
                "This table has event-log columns, but the mapping or values need review."
                if has_errors
                else "This table is ready for event-log analysis."
            ),
            candidate_case_id_column=mapping.case_id_column,
            candidate_milestone_columns=[mapping.timestamp_column],
        )

    milestone_columns = _datetime_columns(df)
    case_column = mapping.case_id_column or _candidate_id_column(df, milestone_columns)
    if case_column and len(milestone_columns) >= 2:
        return LogInputDiagnosis(
            input_type="milestone_table",
            readiness="needs_conversion",
            can_reconstruct_history=True,
            message=(
                "This looks like one row per business object with milestone dates. "
                "Traceory can prepare a candidate event log after you confirm the columns."
            ),
            candidate_case_id_column=case_column,
            candidate_milestone_columns=milestone_columns,
        )
    if case_column:
        return LogInputDiagnosis(
            input_type="snapshot_table",
            readiness="limited",
            can_reconstruct_history=False,
            message=(
                "This looks like a current-state table. Traceory can summarize it, "
                "but cannot reconstruct historical process flow without event history."
            ),
            candidate_case_id_column=case_column,
            candidate_milestone_columns=milestone_columns,
        )
    return LogInputDiagnosis(
        input_type="unknown",
        readiness="not_ready",
        can_reconstruct_history=False,
        message=(
            "Traceory could not identify enough history to build a process. "
            "Review the columns or provide case, activity, and timestamp data."
        ),
        candidate_milestone_columns=milestone_columns,
    )


def _datetime_columns(df: pd.DataFrame) -> list[str]:
    candidates: list[str] = []
    for column in df.columns:
        values = df[column].dropna().head(500)
        if values.empty or pd.api.types.is_numeric_dtype(values):
            continue
        if pd.api.types.is_datetime64_any_dtype(values):
            candidates.append(str(column))
            continue
        text = values.astype(str).str.strip()
        if not text.str.contains(
            r"(?:\d{4}[-/]\d{1,2})|(?:\d{1,2}[-/]\d{1,2}[-/]\d{2,4})",
            regex=True,
        ).any():
            continue
        parsed = pd.to_datetime(text, errors="coerce")
        if parsed.notna().mean() >= 0.8:
            candidates.append(str(column))
    return candidates


def _candidate_id_column(df: pd.DataFrame, excluded: list[str]) -> str | None:
    candidates: list[tuple[int, float, str]] = []
    for column in df.columns:
        if str(column) in excluded:
            continue
        values = df[column].dropna()
        if values.empty:
            continue
        uniqueness = values.nunique() / len(values)
        if uniqueness < 0.8:
            continue
        key = _column_key(str(column))
        named_like_id = any(
            token in key for token in ("id", "number", "reference", "case", "order", "invoice", "ticket")
        )
        if named_like_id:
            candidates.append((1, uniqueness, str(column)))
    return max(candidates, default=(0, 0.0, ""))[-1] or None


def _activity_name(column: str) -> str:
    name = re.sub(r"(?i)(?:_?(?:timestamp|datetime|date|time|at))$", "", column)
    name = re.sub(r"[_-]+", " ", name)
    name = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name).strip()
    return name.capitalize() or column


def _milestone_warnings(
    df: pd.DataFrame,
    case_column: str,
    milestone_columns: list[str],
) -> list[LogValidationIssue]:
    warnings: list[LogValidationIssue] = []
    missing_ids = int(df[case_column].isna().sum())
    if missing_ids:
        warnings.append(LogValidationIssue(
            severity="warning",
            code="missing_business_object_id",
            message=f"{missing_ids} rows have no business object ID and will be skipped.",
            column=case_column,
        ))
    duplicate_ids = int(df[case_column].dropna().duplicated().sum())
    if duplicate_ids:
        warnings.append(LogValidationIssue(
            severity="warning",
            code="duplicate_business_object_id",
            message=f"{duplicate_ids} rows repeat a business object ID.",
            column=case_column,
        ))

    parsed_columns: list[pd.Series] = []
    for column in milestone_columns:
        raw = df[column]
        parsed = pd.to_datetime(raw, errors="coerce")
        parsed_columns.append(parsed)
        invalid = int((raw.notna() & parsed.isna()).sum())
        if invalid:
            warnings.append(LogValidationIssue(
                severity="warning",
                code="invalid_milestone_timestamp",
                message=f"{invalid} values in {column} are not valid timestamps and will be skipped.",
                column=column,
            ))

    out_of_order = pd.Series(False, index=df.index)
    for previous, current in zip(parsed_columns, parsed_columns[1:]):
        out_of_order |= previous.notna() & current.notna() & current.lt(previous)
    count = int(out_of_order.sum())
    if count:
        warnings.append(LogValidationIssue(
            severity="warning",
            code="milestones_out_of_order",
            message=(
                f"{count} rows have milestone dates outside the proposed column order. "
                "Generated events are sorted by timestamp."
            ),
        ))
    return warnings


def _profile_stats(
    df: pd.DataFrame,
    mapping: LogColumnMapping,
    kpi_definitions: list[SuggestedKpiDefinition] | None = None,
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
    transitions = _direct_transitions(work, case_col, activity_col)
    bottlenecks = _transition_waits(transitions)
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
        "domain_kpis": _domain_kpis(kpi_definitions or [], cases, transitions),
    }


def _counts(series) -> list[dict[str, Any]]:
    return [{"name": str(key), "count": int(value)} for key, value in series.items()]


def _source_profile(
    df: pd.DataFrame,
    mapping: LogColumnMapping,
    filename: str = "",
) -> SourceProfile:
    stem = _column_key(Path(filename).stem)
    sensitive_file = any(
        token in stem for token in ("password", "credential", "secret", "token")
    )
    reference_file = any(
        stem.endswith(token)
        for token in ("type", "reason", "category", "lookup", "reference")
    )
    fields = [
        _field_profile(df[column], str(column), mapping, hide_examples=sensitive_file)
        for column in df.columns
    ]
    flags = []
    if df.empty:
        flags.append("empty")
    if reference_file or not any(field.data_type == "datetime" for field in fields):
        flags.append("reference_only")
    if sensitive_file or any("sensitive" in field.roles for field in fields):
        flags.append("sensitive")
    return SourceProfile(fields=fields, flags=flags)


def _field_profile(
    series: pd.Series,
    name: str,
    mapping: LogColumnMapping,
    *,
    hide_examples: bool = False,
) -> SourceFieldProfile:
    values = series.dropna()
    non_null_count = int(len(values))
    unique_count = int(values.nunique(dropna=True))
    data_type, parsed_dates = _field_type(values, name)
    roles = _field_roles(name, data_type, unique_count, non_null_count, mapping)
    examples = (
        []
        if hide_examples or "sensitive" in roles
        else [str(value)[:80] for value in values.drop_duplicates().head(3)]
    )
    date_range = {}
    if parsed_dates is not None and not parsed_dates.empty:
        date_range = {
            "start": parsed_dates.min().isoformat(),
            "end": parsed_dates.max().isoformat(),
        }
    row_count = len(series)
    return SourceFieldProfile(
        name=name,
        data_type=data_type,
        roles=roles,
        non_null_count=non_null_count,
        null_rate=round((row_count - non_null_count) / row_count, 4) if row_count else 0,
        unique_count=unique_count,
        unique_ratio=round(unique_count / non_null_count, 4) if non_null_count else 0,
        examples=examples,
        date_range=date_range,
    )


def _field_type(
    values: pd.Series,
    name: str,
) -> tuple[str, pd.Series | None]:
    if values.empty:
        return "empty", None
    if pd.api.types.is_bool_dtype(values):
        return "boolean", None
    if pd.api.types.is_numeric_dtype(values):
        return "number", None
    sample = values.astype(str).head(500)
    key = _column_key(name)
    date_named = any(token in key for token in ("date", "time", "timestamp"))
    date_shaped = sample.str.contains(r"[-/:T]", regex=True).mean() >= 0.8
    if date_named or date_shaped:
        parsed = pd.to_datetime(values, errors="coerce", format="mixed")
        if parsed.notna().mean() >= 0.8:
            return "datetime", parsed.dropna()
    return "text", None


def _field_roles(
    name: str,
    data_type: str,
    unique_count: int,
    non_null_count: int,
    mapping: LogColumnMapping,
) -> list[str]:
    key = _column_key(name)
    roles = []
    identifier_named = any(
        key.endswith(token) for token in ("id", "number", "code", "key")
    )
    mostly_unique = non_null_count > 0 and unique_count / non_null_count >= 0.8
    generic_identifier = (
        key == "column1" and data_type in {"number", "text"} and mostly_unique
    )
    if name == mapping.case_id_column or (identifier_named and mostly_unique) or generic_identifier:
        roles.append("identifier")
    if data_type == "datetime":
        roles.append("date")
    if any(token in key for token in ("status", "state", "outcome", "result", "stage")):
        roles.append("status")
    if data_type == "number" and any(
        token in key
        for token in ("amount", "price", "cost", "total", "value", "revenue", "quantity")
    ):
        roles.append("amount")
    if any(token in key for token in ("description", "comment", "note", "title", "label")):
        roles.append("description")
    sensitive_tokens = {
        "email",
        "phone",
        "address",
        "birthdate",
        "dateofbirth",
        "ssn",
        "taxid",
        "iban",
        "bankaccount",
    }
    if key in sensitive_tokens or any(key.endswith(token) for token in sensitive_tokens):
        roles.append("sensitive")
    return roles


def _direct_transitions(df: pd.DataFrame, case_col: str, activity_col: str) -> pd.DataFrame:
    transitions = df[[case_col, activity_col, "_ts"]].copy()
    grouped = transitions.groupby(case_col, sort=False)
    transitions["target"] = grouped[activity_col].shift(-1)
    transitions["_next_ts"] = grouped["_ts"].shift(-1)
    transitions = transitions.dropna(subset=["target"])
    transitions["source"] = transitions[activity_col].astype(str)
    transitions["target"] = transitions["target"].astype(str)
    transitions["waiting_seconds"] = (
        transitions["_next_ts"] - transitions["_ts"]
    ).dt.total_seconds()
    return transitions[[case_col, "source", "target", "waiting_seconds"]]


def _transition_waits(transitions: pd.DataFrame) -> list[dict[str, Any]]:
    waits = transitions.dropna(subset=["waiting_seconds"])
    if waits.empty:
        return []
    result = (
        waits.groupby(["source", "target"])["waiting_seconds"]
        .mean()
        .sort_values(ascending=False)
        .head(10)
    )
    return [
        {"transition": f"{source} -> {target}", "average_waiting_seconds": float(value)}
        for (source, target), value in result.items()
    ]

def _domain_kpis(
    definitions: list[SuggestedKpiDefinition],
    cases: list[CaseSummary],
    transitions: pd.DataFrame,
) -> list[dict[str, str]]:
    if not cases:
        return []

    result: list[dict[str, str]] = []
    for definition in definitions:
        if definition.calculation == "case_share":
            count = sum(_case_matches(case, definition) for case in cases)
            result.append({
                "label": definition.label,
                "value": f"{count / len(cases) * 100:.1f}%",
                "reference": (
                    f"{count:,} of {len(cases):,} cases matched the registered "
                    f"activity rule ({definition.match})."
                ),
                "source": "backend_registered_operator",
            })
        elif definition.calculation == "average_case_duration":
            durations = [
                case.duration_seconds
                for case in cases
                if case.duration_seconds is not None and _case_matches(case, definition)
            ]
            if durations:
                result.append({
                    "label": definition.label,
                    "value": _format_duration(sum(durations) / len(durations)),
                    "reference": f"Average elapsed duration across {len(durations):,} matching cases.",
                    "source": "backend_registered_operator",
                })
        elif definition.calculation == "average_time_between":
            waits = _average_direct_wait(
                transitions,
                definition.from_activity,
                definition.to_activity,
            )
            if waits is not None:
                result.append({
                    "label": definition.label,
                    "value": _format_duration(waits),
                    "reference": (
                        f"Average direct waiting time from '{definition.from_activity}' "
                        f"to '{definition.to_activity}'."
                    ),
                    "source": "backend_registered_operator",
                })
    return result


def _case_matches(case: CaseSummary, definition: SuggestedKpiDefinition) -> bool:
    terms = {term.casefold() for term in definition.include_activities if term.strip()}
    if not terms:
        return True
    activities = {item.strip().casefold() for item in case.variant.split(" -> ")}
    return terms <= activities if definition.match == "all" else bool(terms & activities)


def _average_direct_wait(
    transitions: pd.DataFrame,
    from_activity: str | None,
    to_activity: str | None,
) -> float | None:
    if not from_activity or not to_activity:
        return None
    matches = transitions[
        transitions["source"].str.casefold().eq(from_activity.casefold())
        & transitions["target"].str.casefold().eq(to_activity.casefold())
    ]["waiting_seconds"].dropna()
    return float(matches.mean()) if not matches.empty else None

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
            start_timestamp=_iso_or_none(row.start),
            end_timestamp=_iso_or_none(row.end),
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


def _apply_case_filter_context(
    work: pd.DataFrame,
    mapping: LogColumnMapping,
    context: CaseFilterContext,
    suggested_filters: list[SuggestedCaseFilter] | None = None,
) -> pd.DataFrame:
    if context.preset in (None, "all") and all(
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


def _source_value(value: Any) -> Any:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if hasattr(value, "item"):
        return value.item()
    return value
