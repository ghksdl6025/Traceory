from pathlib import Path
from typing import Any

import pandas as pd
from pandas.errors import EmptyDataError, ParserError

from process_app.schemas.api_log_profile import (
    LogColumnMapping,
    LogPreviewResponse,
    LogProfileResponse,
    LogValidationIssue,
)
from process_app.services.log_service import LogService


CASE_CANDIDATES = ["case_id", "case:concept:name", "Case ID", "case", "id"]
ACTIVITY_CANDIDATES = ["activity", "concept:name", "Activity", "task"]
TIMESTAMP_CANDIDATES = ["timestamp", "time:timestamp", "Timestamp", "completeTime"]
RESOURCE_CANDIDATES = ["resource", "org:resource", "Resource", "user"]


class LogProfileService:
    def __init__(self, log_service: LogService | None = None) -> None:
        self.log_service = log_service or LogService()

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

        df = _read_csv(Path(log.stored_path))
        mapping = log.column_mapping or _detect_mapping(list(df.columns))
        issues = _validate(df, mapping)
        valid = not any(issue.severity == "error" for issue in issues)
        stats = _profile_stats(df, mapping) if valid else {}

        return LogProfileResponse(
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

    def save_mapping(self, log_id: str, mapping: LogColumnMapping):
        return self.log_service.save_column_mapping(log_id, mapping)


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
    by_lower = {column.lower(): column for column in columns}
    for candidate in candidates:
        if candidate.lower() in by_lower:
            return by_lower[candidate.lower()]
    return None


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


def _profile_stats(df: pd.DataFrame, mapping: LogColumnMapping) -> dict[str, Any]:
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
        "simple_bottleneck_candidates": _transition_waits(work, case_col, activity_col),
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
