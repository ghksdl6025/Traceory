"""Generic, deterministic comparisons over categorical event-log attributes."""

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any, Literal

import pandas as pd

from process_app.services.question_intent import asks_cause, best_label_match
from tools.event_log_tools import load_log
from tools.process_mining_core import ordered_events


ComparisonMetric = Literal["terminal_outcome", "cycle_time", "rework"]


@dataclass(frozen=True)
class DeterministicComparison:
    metric: ComparisonMetric
    summary: str
    payload: dict[str, Any]


def compare_from_question(
    question: str,
    *,
    event_log_path: str | Path,
    language: str = "English",
) -> DeterministicComparison | None:
    normalized = " ".join(question.casefold().split())
    if not re.search(
        r"\b(cause|why|responsible|associated|compare|difference|higher|lower|more|less|"
        r"slower|faster|longer|duration|cycle time|delay|wait|rework|repeat|refund|cancel|"
        r"reject|missing|warum|ursache|langsamer|schneller|nacharbeit)\b",
        normalized,
    ):
        return None
    frame = ordered_events(load_log(event_log_path))
    attribute, mentioned_values = _question_attribute(frame, normalized)
    if attribute is None:
        return None
    outcome = _question_outcome(frame, normalized)
    if outcome is not None:
        return _outcome_comparison(frame, attribute, outcome, mentioned_values, normalized, language)
    if re.search(r"\b(rework|repeat|repeated|nacharbeit|wiederholt)\b", normalized):
        return _rework_comparison(frame, attribute, mentioned_values, language)
    if re.search(r"\b(slower|faster|longer|duration|cycle time|delay|wait|langsam|dauer|warte)\b", normalized):
        return _duration_comparison(frame, attribute, mentioned_values, language)
    return None


def _question_attribute(frame: pd.DataFrame, question: str) -> tuple[str | None, list[str]]:
    excluded = {
        "case_id", "activity", "timestamp", "source_file", "source_log_id",
        "source_row_number", "_source_order", "_ts",
    }
    matches: list[tuple[int, str, str]] = []
    for column in frame.columns:
        if str(column).casefold() in excluded or not 1 < frame[column].nunique(dropna=True) <= 50:
            continue
        label = str(column).casefold().replace("_", " ")
        if re.search(rf"(?<!\w){re.escape(label)}(?!\w)", question):
            matches.append((0, str(column), ""))
        for raw_value in frame[column].dropna().astype(str).unique():
            value = " ".join(raw_value.split())
            if re.search(rf"(?<!\w){re.escape(value.casefold())}(?!\w)", question):
                matches.append((len(value), str(column), value))
    if not matches:
        return None, []
    _, attribute, _ = max(matches)
    return attribute, [value for _, column, value in matches if column == attribute and value]


def _question_outcome(frame: pd.DataFrame, question: str) -> str | None:
    outcomes = tuple(
        frame.groupby("case_id", sort=False).tail(1)["activity"].astype(str).unique()
    )
    return best_label_match(question, outcomes)


def _outcome_comparison(
    frame: pd.DataFrame,
    attribute: str,
    outcome: str,
    mentioned_values: list[str],
    question: str,
    language: str,
) -> DeterministicComparison:
    cases = frame.groupby("case_id", sort=False).tail(1)
    rows = []
    for value, group in cases.groupby(attribute, sort=False):
        total = len(group)
        count = int(group["activity"].eq(outcome).sum())
        rows.append({
            "attribute": attribute, "value": str(value), "outcome": outcome,
            "case_count": count, "total_case_count": total,
            "rate": count / total if total else 0,
        })
    rows = _target_first(rows, mentioned_values)
    rates = {round(row["rate"], 12) for row in rows}
    confounded = _confounded_attributes(cases, attribute)
    comparison = _format_rows(rows, "case_count", "total_case_count")
    target = mentioned_values[0] if mentioned_values else attribute
    causal = asks_cause(question)
    highest = max(rows, key=lambda row: row["rate"])
    leaders = [row for row in rows if row["rate"] == highest["rate"]]
    other_rows = [row for row in rows if row not in leaders]
    other_comparison = _format_rows(other_rows, "case_count", "total_case_count") if other_rows else ""
    if language == "German":
        direct_answer = (
            f"{highest['value']} hat die höchste aufgezeichnete Quote für {outcome}: "
            f"{highest['case_count']} von {highest['total_case_count']}. "
            if len(leaders) == 1 else
            f"Die höchste aufgezeichnete Quote für {outcome} ist zwischen {', '.join(row['value'] for row in leaders)} gleich. "
        )
        summary = (
            (f"Die Arbeitsdatei belegt nicht, dass {target} {outcome} verursacht. " if causal else "")
            + ("" if causal else direct_answer)
            + (
                f"Andere aufgezeichnete Gruppen: {other_comparison}. "
                if not causal and len(leaders) == 1 and other_comparison
                else f"Der aufgezeichnete Vergleich nach {attribute} lautet: {comparison}. "
            )
            + ("Die Ergebnisquote unterscheidet sich nicht. " if len(rates) == 1 else "Das zeigt einen Zusammenhang, aber keine Ursache. ")
            + _confound_text(attribute, confounded, language)
        )
    else:
        direct_answer = (
            f"{highest['value']} has the highest recorded {outcome} rate: "
            f"{highest['case_count']} of {highest['total_case_count']}. "
            if len(leaders) == 1 else
            f"The highest recorded {outcome} rate is tied across {', '.join(row['value'] for row in leaders)}. "
        )
        summary = (
            (f"The log does not prove that {target} causes {outcome}. " if causal else "")
            + ("" if causal else direct_answer)
            + (
                f"Other recorded groups: {other_comparison}. "
                if not causal and len(leaders) == 1 and other_comparison
                else f"The final recorded {attribute} comparison for {outcome} is {comparison}. "
            )
            + ("The outcome rate does not differ. " if len(rates) == 1 else "This shows an association, not proof of cause. ")
            + _confound_text(attribute, confounded, language)
        )
    return DeterministicComparison(
        metric="terminal_outcome",
        summary=summary.strip(),
        payload={"metric": "terminal_outcome", "attribute": attribute, "outcome": outcome, "rows": rows, "confounded_attributes": confounded},
    )


def _duration_comparison(
    frame: pd.DataFrame,
    attribute: str,
    mentioned_values: list[str],
    language: str,
) -> DeterministicComparison:
    grouped = frame.groupby("case_id", sort=False)
    cases = grouped["timestamp"].agg(["min", "max"])
    cases[attribute] = grouped[attribute].first()
    unstable = grouped[attribute].nunique(dropna=True).gt(1)
    excluded_case_count = int(unstable.sum())
    cases = cases.loc[~unstable]
    cases["duration_hours"] = (cases["max"] - cases["min"]).dt.total_seconds() / 3600
    rows = [
        {
            "attribute": attribute, "value": str(value), "case_count": len(group),
            "average_hours": float(group["duration_hours"].mean()),
            "median_hours": float(group["duration_hours"].median()),
        }
        for value, group in cases.groupby(attribute, sort=False)
    ]
    rows = _target_first(rows, mentioned_values)
    comparison = "; ".join(
        f"{row['value']}: {_duration(row['average_hours'], language)} average across {row['case_count']} cases"
        for row in rows
    )
    target = mentioned_values[0] if mentioned_values else attribute
    summary = (
        f"The recorded duration comparison for {target} is {comparison}. This is an association, not proof that {attribute} caused the difference."
        + (f" {excluded_case_count} cases changed {attribute} and were excluded." if excluded_case_count else "")
        if language != "German"
        else f"Der aufgezeichnete Laufzeitvergleich für {target} lautet: {comparison}. Das ist ein Zusammenhang, kein Ursachenbeleg."
    )
    return DeterministicComparison("cycle_time", summary, {"metric": "cycle_time", "attribute": attribute, "rows": rows, "excluded_unstable_cases": excluded_case_count})


def _rework_comparison(
    frame: pd.DataFrame,
    attribute: str,
    mentioned_values: list[str],
    language: str,
) -> DeterministicComparison:
    grouped = frame.groupby("case_id", sort=False)
    cases = pd.DataFrame({attribute: grouped[attribute].first()})
    unstable = grouped[attribute].nunique(dropna=True).gt(1)
    excluded_case_count = int(unstable.sum())
    cases = cases.loc[~unstable]
    counts = frame.groupby(["case_id", "activity"]).size()
    extra = counts.sub(1).clip(lower=0).groupby(level=0).sum()
    cases["extra_repetitions"] = extra.reindex(cases.index, fill_value=0)
    cases["has_rework"] = cases["extra_repetitions"].gt(0)
    rows = [
        {
            "attribute": attribute, "value": str(value), "total_case_count": len(group),
            "affected_case_count": int(group["has_rework"].sum()),
            "extra_repetitions": int(group["extra_repetitions"].sum()),
            "rate": float(group["has_rework"].mean()),
        }
        for value, group in cases.groupby(attribute, sort=False)
    ]
    rows = _target_first(rows, mentioned_values)
    comparison = _format_rows(rows, "affected_case_count", "total_case_count")
    target = mentioned_values[0] if mentioned_values else attribute
    summary = (
        f"The recorded rework comparison for {target} is {comparison}. Repetition may be expected work, so this shows an association rather than a cause."
        + (f" {excluded_case_count} cases changed {attribute} and were excluded." if excluded_case_count else "")
        if language != "German"
        else f"Der aufgezeichnete Nacharbeitsvergleich für {target} lautet: {comparison}. Wiederholung kann vorgesehen sein und belegt keine Ursache."
    )
    return DeterministicComparison("rework", summary, {"metric": "rework", "attribute": attribute, "rows": rows, "excluded_unstable_cases": excluded_case_count})


def _confounded_attributes(cases: pd.DataFrame, selected: str) -> list[str]:
    excluded = {"case_id", "activity", "timestamp", "source_file", "source_log_id", "source_row_number", "_source_order", "_ts", selected}
    result = []
    for other in cases.columns:
        if str(other).casefold() in excluded or not 1 < cases[other].nunique(dropna=True) <= 50:
            continue
        pairs = cases[[selected, other]].dropna().drop_duplicates()
        if len(pairs) == cases[selected].nunique(dropna=True) == cases[other].nunique(dropna=True):
            result.append(str(other))
    return result


def _confound_text(attribute: str, confounded: list[str], language: str) -> str:
    if not confounded:
        return ""
    names = ", ".join(confounded)
    return (
        f"{attribute.replace('_', ' ').capitalize()} overlaps completely with {names}, so their effects cannot be separated from this log."
        if language != "German"
        else f"{attribute} überschneidet sich vollständig mit {names}; ihre Effekte lassen sich in dieser Arbeitsdatei nicht trennen."
    )


def _format_rows(rows: list[dict[str, Any]], numerator: str, denominator: str) -> str:
    shown = rows if len(rows) <= 6 else rows[:5]
    text = "; ".join(f"{row['value']}: {row[numerator]} of {row[denominator]}" for row in shown)
    return text + (f"; {len(rows) - len(shown)} other values omitted" if len(shown) < len(rows) else "")


def _target_first(rows: list[dict[str, Any]], mentioned_values: list[str]) -> list[dict[str, Any]]:
    targets = {value.casefold() for value in mentioned_values}
    return sorted(rows, key=lambda row: (row["value"].casefold() not in targets, row["value"].casefold()))


def _duration(hours: float, language: str) -> str:
    value, unit = (hours / 24, "days" if language != "German" else "Tage") if hours >= 48 else (hours, "hours" if language != "German" else "Stunden")
    rounded = round(value, 1)
    return f"{int(rounded) if rounded.is_integer() else rounded:g} {unit}"
