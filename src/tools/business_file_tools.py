"""Read-only metadata and relationship evidence for business files."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

import pandas as pd

from tools.event_log_io import read_event_log


_ID_WORDS = {"id", "key", "code", "number", "no", "ref", "reference"}
_DATE_WORDS = {"date", "time", "timestamp", "created", "updated", "started", "ended"}


def profile_business_file(file_path: str) -> dict[str, Any]:
    """Return a compact data dictionary without changing the source file."""
    frame = read_event_log(file_path)
    return {
        "filename": Path(file_path).name,
        "row_count": len(frame),
        "column_count": len(frame.columns),
        "columns": [_column_profile(str(column), frame[column]) for column in frame.columns],
    }


def validate_business_relationship(
    left_file_path: str,
    left_column: str,
    right_file_path: str,
    right_column: str,
) -> dict[str, Any]:
    """Validate an AI-proposed column relationship against actual values."""
    left = read_event_log(left_file_path)
    right = read_event_log(right_file_path)
    if left_column not in left.columns or right_column not in right.columns:
        raise ValueError("A proposed relationship column does not exist.")

    left_values = _value_counts(left[left_column])
    right_values = _value_counts(right[right_column])
    shared = set(left_values) & set(right_values)
    left_rate = len(shared) / max(len(left_values), 1)
    right_rate = len(shared) / max(len(right_values), 1)
    left_repeats = any(left_values[value] > 1 for value in shared)
    right_repeats = any(right_values[value] > 1 for value in shared)
    cardinality = (
        "many_to_many" if left_repeats and right_repeats
        else "many_to_one" if left_repeats
        else "one_to_many" if right_repeats
        else "one_to_one"
    )
    supported = len(shared) >= 2 and max(left_rate, right_rate) >= 0.2 and cardinality != "many_to_many"
    evidence_score = round(
        min(30, 30 * max(left_rate, right_rate))
        + (15 if cardinality != "many_to_many" else 0)
    )
    return {
        "supported": supported,
        "evidence_score": evidence_score,
        "left_column": left_column,
        "right_column": right_column,
        "left_row_count": len(left),
        "right_row_count": len(right),
        "matched_distinct_count": len(shared),
        "unmatched_left_distinct_count": len(left_values) - len(shared),
        "unmatched_right_distinct_count": len(right_values) - len(shared),
        "duplicate_left_rows": sum(max(0, count - 1) for count in left_values.values()),
        "duplicate_right_rows": sum(max(0, count - 1) for count in right_values.values()),
        "left_match_rate": round(left_rate, 4),
        "right_match_rate": round(right_rate, 4),
        "cardinality": cardinality,
        "sample_matches": sorted(shared)[:5],
        "reason": (
            "Actual values support a safe relationship."
            if supported
            else "Actual values do not support a safe relationship."
        ),
    }


def _column_profile(name: str, series: pd.Series) -> dict[str, Any]:
    populated = series.dropna()
    distinct = populated.astype(str).str.strip().replace("", pd.NA).dropna().nunique()
    words = set(re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", name).casefold().replace("_", " ").split())
    date_candidate = bool(words & _DATE_WORDS) or pd.api.types.is_datetime64_any_dtype(populated)
    parsed_dates = pd.to_datetime(populated, errors="coerce") if date_candidate else None
    date_rate = float(parsed_dates.notna().mean()) if parsed_dates is not None and len(populated) else 0.0
    kind = (
        "timestamp" if words & _DATE_WORDS and date_rate >= 0.8
        else "identifier" if words & _ID_WORDS or (len(populated) and distinct / len(populated) >= 0.95)
        else "number" if pd.api.types.is_numeric_dtype(populated)
        else "text"
    )
    return {
        "name": name,
        "kind": kind,
        "non_null_count": len(populated),
        "distinct_count": int(distinct),
        "uniqueness_ratio": round(distinct / max(len(populated), 1), 4),
        "null_rate": round(1 - len(populated) / max(len(series), 1), 4),
        "date_parse_rate": round(date_rate, 4),
    }


def _value_counts(series: pd.Series) -> dict[str, int]:
    result: dict[str, int] = {}
    for value in series.dropna():
        key = str(value).strip().casefold()
        if key:
            result[key] = result.get(key, 0) + 1
    return result
