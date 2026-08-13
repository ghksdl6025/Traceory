"""Deterministic comparison of documented elapsed-time targets with event-log transitions."""

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any, Literal

from tools.event_log_tools import (
    activity_labels_mentioned,
    get_transition_waiting_times_core,
    load_log,
)


@dataclass(frozen=True)
class PolicyComplianceEvaluation:
    status: Literal["answered", "needs_clarification"]
    summary: str
    payload: dict[str, Any]


_DURATION = re.compile(
    r"\b(?P<value>\d+(?:[.,]\d+)?)\s*"
    r"(?P<business>business\s+)?"
    r"(?P<unit>minutes?|hours?|days?|weeks?|minuten?|stunden?|tage?|wochen?)\b",
    re.IGNORECASE,
)
_HOUR_FACTORS = {
    "minute": 1 / 60,
    "minutes": 1 / 60,
    "minuten": 1 / 60,
    "hour": 1,
    "hours": 1,
    "stunde": 1,
    "stunden": 1,
    "day": 24,
    "days": 24,
    "tag": 24,
    "tage": 24,
    "week": 168,
    "weeks": 168,
    "woche": 168,
    "wochen": 168,
}


def evaluate_policy_compliance(
    policy_sentence: str,
    *,
    event_log_path: str | Path,
    language: str = "English",
) -> PolicyComplianceEvaluation | None:
    """Evaluate one explicit elapsed-time rule without interpreting business intent."""
    targets = list(_DURATION.finditer(policy_sentence))
    if len(targets) != 1:
        return None
    target = targets[0]
    if target.group("business"):
        return _clarification(
            policy_sentence,
            "The rule uses business time, but the attached document does not define its calendar. Please confirm the working calendar before checking compliance.",
            language,
            reason="business_calendar_required",
        )

    value = float(target.group("value").replace(",", "."))
    unit = target.group("unit").casefold()
    threshold_hours = value * _HOUR_FACTORS[unit]
    frame = load_log(event_log_path).sort_values(["case_id", "timestamp"])
    activities = frame["activity"].astype(str).unique().tolist()
    mentioned = set(activity_labels_mentioned(policy_sentence, activities))
    transitions = {
        (str(current), str(nxt))
        for _, case in frame.groupby("case_id", sort=False)
        for current, nxt in zip(case["activity"], case["activity"].iloc[1:])
        if str(current) in mentioned and str(nxt) in mentioned
    }

    if len(transitions) != 1:
        candidates = _candidate_transitions(frame, mentioned)
        candidate_text = ", ".join(f"{start} to {end}" for start, end in candidates[:4])
        if len(mentioned) == 1 and candidate_text:
            detail = f" The recorded candidate is {candidate_text}."
        elif candidate_text:
            detail = f" Possible recorded transitions are {candidate_text}."
        else:
            detail = ""
        return _clarification(
            policy_sentence,
            f"The document sets a target of {value:g} {target.group('unit')}, but does not identify one unambiguous start-to-end transition."
            f"{detail} Please confirm which transition the target measures.",
            language,
            reason="transition_required",
            payload={
                "threshold": {"value": value, "unit": unit, "hours": threshold_hours},
                "mentioned_activities": sorted(mentioned),
                "candidate_transitions": [list(item) for item in candidates],
            },
        )

    from_activity, to_activity = next(iter(transitions))
    waits = get_transition_waiting_times_core(from_activity, to_activity, event_log_path)
    rows = waits.get("per_case_waiting_times", [])
    if not rows:
        return _clarification(
            policy_sentence,
            f"The rule maps to {from_activity} → {to_activity}, but no directly-following occurrences were found.",
            language,
            reason="transition_not_observed",
        )

    evaluated_rows = [
        {**row, "threshold_hours": threshold_hours, "breached": float(row["waiting_hours"]) > threshold_hours}
        for row in rows
    ]
    breached = [row for row in evaluated_rows if row["breached"]]
    affected_cases = sorted({str(row["case_id"]) for row in breached})
    occurrence_count = len(evaluated_rows)
    breach_count = len(breached)
    breach_rate = breach_count / occurrence_count
    threshold_label = f"{value:g} {target.group('unit')}"
    transition_label = f"{from_activity} to {to_activity}"
    if language == "German":
        summary = (
            f"{breach_count} von {occurrence_count} aufgezeichneten Übergängen {transition_label} "
            f"überschritten das dokumentierte Ziel von {threshold_label} ({breach_rate:.1%})."
        )
    else:
        summary = (
            f"{breach_count} of {occurrence_count} recorded {transition_label} handoffs exceeded "
            f"the documented {threshold_label} target ({breach_rate:.1%})."
        )
    if affected_cases:
        shown = ", ".join(affected_cases[:5])
        summary += (
            f" Affected cases: {shown}."
            if language != "German"
            else f" Betroffene Vorgänge: {shown}."
        )

    return PolicyComplianceEvaluation(
        status="answered",
        summary=summary,
        payload={
            "metric": "elapsed_time_policy_compliance",
            "policy_sentence": policy_sentence,
            "threshold": {"value": value, "unit": unit, "hours": threshold_hours},
            "transition": {"from_activity": from_activity, "to_activity": to_activity},
            "occurrence_count": occurrence_count,
            "case_count": len({str(row["case_id"]) for row in evaluated_rows}),
            "breach_count": breach_count,
            "affected_case_count": len(affected_cases),
            "affected_case_ids": affected_cases,
            "breach_rate": breach_rate,
            "per_occurrence": evaluated_rows,
        },
    )


def _candidate_transitions(frame, mentioned: set[str]) -> list[tuple[str, str]]:
    pairs = {
        (str(current), str(nxt))
        for _, case in frame.groupby("case_id", sort=False)
        for current, nxt in zip(case["activity"], case["activity"].iloc[1:])
        if str(current) in mentioned or str(nxt) in mentioned
    }
    return sorted(pairs)


def _clarification(
    policy_sentence: str,
    message: str,
    language: str,
    *,
    reason: str,
    payload: dict[str, Any] | None = None,
) -> PolicyComplianceEvaluation:
    prefix = "Klärung erforderlich: " if language == "German" else "Clarification needed: "
    return PolicyComplianceEvaluation(
        status="needs_clarification",
        summary=prefix + message,
        payload={"metric": "elapsed_time_policy_compliance", "policy_sentence": policy_sentence, "reason": reason, **(payload or {})},
    )
