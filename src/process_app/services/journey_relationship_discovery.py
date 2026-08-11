"""Discover and validate identifier relationships between Journey source files."""

import hashlib
from numbers import Real
import re

import pandas as pd

from process_app.schemas.api_journeys import RelationshipSuggestion


IDENTIFIER_HINTS = ("id", "number", "no", "code", "reference", "ref")
NON_IDENTIFIER_HINTS = (
    "amount", "total", "price", "cost", "quantity", "qty", "percent",
    "percentage", "rate", "duration", "balance", "revenue", "tax", "vat",
    "discount", "fee", "date", "time",
)


def find_relationship(
    left_log,
    left: pd.DataFrame,
    right_log,
    right: pd.DataFrame,
    left_column: str,
    right_column: str,
) -> RelationshipSuggestion | None:
    limit = max(1, len(left.columns) * len(right.columns))
    return next(
        (
            item
            for item in relationship_suggestions(left_log, left, right_log, right, limit=limit)
            if item.left_column == left_column and item.right_column == right_column
        ),
        None,
    )


def revalidate_relationship(
    suggestion: RelationshipSuggestion,
    source_by_id: dict,
) -> RelationshipSuggestion | None:
    left_source = source_by_id.get(suggestion.left_log_id)
    right_source = source_by_id.get(suggestion.right_log_id)
    if left_source is None or right_source is None:
        return None
    left_log, left = left_source
    right_log, right = right_source
    if suggestion.left_column not in left.columns or suggestion.right_column not in right.columns:
        return None
    left_values = value_index(left[suggestion.left_column])
    right_values = value_index(right[suggestion.right_column])
    shared = set(left_values) & set(right_values)
    left_rate = len(shared) / max(len(left_values), 1)
    right_rate = len(shared) / max(len(right_values), 1)
    relationship_cardinality = cardinality(left_values, right_values, shared)
    if len(shared) < 2 or max(left_rate, right_rate) < 0.2 or relationship_cardinality == "many_to_many":
        return None
    return RelationshipSuggestion(
        suggestion_id=suggestion.suggestion_id,
        left_log_id=left_log.log_id,
        right_log_id=right_log.log_id,
        left_filename=left_log.original_filename,
        right_filename=right_log.original_filename,
        left_column=suggestion.left_column,
        right_column=suggestion.right_column,
        left_row_count=len(left),
        right_row_count=len(right),
        matched_distinct_count=len(shared),
        left_match_rate=round(left_rate, 4),
        right_match_rate=round(right_rate, 4),
        unmatched_left_distinct_count=len(left_values) - len(shared),
        unmatched_right_distinct_count=len(right_values) - len(shared),
        duplicate_left_rows=sum(max(0, len(rows) - 1) for rows in left_values.values()),
        duplicate_right_rows=sum(max(0, len(rows) - 1) for rows in right_values.values()),
        cardinality=relationship_cardinality,
        sample_matches=[left_values[key][0] for key in sorted(shared)[:5]],
        unmatched_left_examples=[left_values[key][0] for key in sorted(set(left_values) - shared)[:5]],
        unmatched_right_examples=[right_values[key][0] for key in sorted(set(right_values) - shared)[:5]],
        rationale=[
            f"{len(shared)} distinct values appear in both columns.",
            f"{left_rate:.1%} of {left_log.original_filename} identifiers have a match.",
            cardinality_explanation(relationship_cardinality),
        ],
    )


def relationship_suggestions(
    left_log,
    left: pd.DataFrame,
    right_log,
    right: pd.DataFrame,
    *,
    limit: int = 5,
    include_many_to_many: bool = False,
):
    candidates: list[tuple[tuple[int, float, int, str, str], RelationshipSuggestion]] = []
    for left_column in identifier_columns(left):
        left_values = value_index(left[left_column])
        for right_column in identifier_columns(right):
            if not identifier_names_match(left_column, right_column):
                continue
            right_values = value_index(right[right_column])
            shared = set(left_values) & set(right_values)
            if len(shared) < 2:
                continue
            left_rate = len(shared) / len(left_values)
            right_rate = len(shared) / len(right_values)
            if max(left_rate, right_rate) < 0.2:
                continue

            left_duplicates = sum(max(0, len(rows) - 1) for rows in left_values.values())
            right_duplicates = sum(max(0, len(rows) - 1) for rows in right_values.values())
            relationship_cardinality = cardinality(left_values, right_values, shared)
            if relationship_cardinality == "many_to_many" and not include_many_to_many:
                continue
            suggestion = RelationshipSuggestion(
                suggestion_id=hashlib.sha256(
                    f"{left_log.log_id}:{left_column}:{right_log.log_id}:{right_column}".encode()
                ).hexdigest()[:12],
                left_log_id=left_log.log_id,
                right_log_id=right_log.log_id,
                left_filename=left_log.original_filename,
                right_filename=right_log.original_filename,
                left_column=str(left_column),
                right_column=str(right_column),
                left_row_count=len(left),
                right_row_count=len(right),
                matched_distinct_count=len(shared),
                left_match_rate=round(left_rate, 4),
                right_match_rate=round(right_rate, 4),
                unmatched_left_distinct_count=len(left_values) - len(shared),
                unmatched_right_distinct_count=len(right_values) - len(shared),
                duplicate_left_rows=left_duplicates,
                duplicate_right_rows=right_duplicates,
                cardinality=relationship_cardinality,
                sample_matches=[left_values[key][0] for key in sorted(shared)[:5]],
                unmatched_left_examples=[left_values[key][0] for key in sorted(set(left_values) - shared)[:5]],
                unmatched_right_examples=[right_values[key][0] for key in sorted(set(right_values) - shared)[:5]],
                rationale=[
                    f"{len(shared)} distinct values appear in both columns.",
                    f"{left_rate:.1%} of {left_log.original_filename} identifiers have a match.",
                    cardinality_explanation(relationship_cardinality),
                ],
            )
            score = (
                identifier_name_score(left_column) + identifier_name_score(right_column),
                min(left_rate, right_rate),
                len(shared),
                str(left_column),
                str(right_column),
            )
            candidates.append((score, suggestion))
    ranked = [item for _, item in sorted(candidates, key=lambda pair: pair[0], reverse=True)]
    safe = [item for item in ranked if item.cardinality != "many_to_many"][:limit]
    unsafe = [item for item in ranked if item.cardinality == "many_to_many"][:limit]
    return safe + unsafe if include_many_to_many else safe


def identifier_columns(frame: pd.DataFrame) -> list[str]:
    columns: list[str] = []
    for column in frame.columns:
        series = frame[column].dropna()
        name = str(column)
        generated_name = re.fullmatch(r"column\s+\d+", name.casefold().strip())
        if (
            series.empty
            or generated_name
            or is_non_identifier_column(name)
            or pd.api.types.is_datetime64_any_dtype(series)
            or (pd.api.types.is_numeric_dtype(series) and identifier_name_score(name) == 0)
        ):
            continue
        distinct = series.astype(str).str.strip().replace("", pd.NA).dropna().nunique()
        if distinct >= 2 and (identifier_name_score(name) > 0 or distinct / len(series) >= 0.5):
            columns.append(name)
    return columns


def identifier_name_score(column: str) -> int:
    return sum(hint in name_words(column) for hint in IDENTIFIER_HINTS)


def is_non_identifier_column(column: str) -> bool:
    return any(hint in name_words(column) for hint in NON_IDENTIFIER_HINTS)


def name_words(value: str) -> list[str]:
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", value)
    return spaced.casefold().replace("_", " ").replace("-", " ").split()


def identifier_names_match(left: str, right: str) -> bool:
    left_words = name_words(left)
    right_words = name_words(right)
    if left_words == right_words:
        return True
    generic = set(IDENTIFIER_HINTS)
    return bool((set(left_words) - generic) & (set(right_words) - generic))


def value_index(series: pd.Series) -> dict[str, list[str]]:
    values: dict[str, list[str]] = {}
    for raw in series.dropna():
        display = str(raw).strip()
        if display:
            values.setdefault(display.casefold(), []).append(display)
    return values


def normalize_identifier(value) -> str:
    if pd.isna(value):
        return ""
    if isinstance(value, Real) and not isinstance(value, bool) and float(value).is_integer():
        return str(int(value))
    return str(value).strip().casefold()


def cardinality(left, right, shared: set[str]) -> str:
    left_many = any(len(left[key]) > 1 for key in shared)
    right_many = any(len(right[key]) > 1 for key in shared)
    if left_many and right_many:
        return "many_to_many"
    if left_many:
        return "many_to_one"
    if right_many:
        return "one_to_many"
    return "one_to_one"


def cardinality_explanation(value: str) -> str:
    return {
        "one_to_one": "Each shared identifier appears once in both files.",
        "one_to_many": "One left-side record can match multiple right-side rows.",
        "many_to_one": "Multiple left-side rows can match one right-side record.",
        "many_to_many": "Identifiers repeat on both sides; review before continuing.",
    }[value]
