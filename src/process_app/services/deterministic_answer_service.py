"""Fast, local answers for common process questions that do not need an LLM."""

from collections import Counter
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
import re
from typing import Any, Literal

from pi_schemas.evidence import EvidenceRef
from process_app.services.deterministic_comparison_service import compare_from_question
from process_app.services.question_intent import (
    asks_cause,
    asks_log_overview,
    asks_interpretation,
    best_label_match,
    requires_dedicated_route,
)
from tools.event_log_tools import (
    detect_rework_loops_core,
    get_activity_statistics_core,
    get_average_waiting_times_core,
    get_case_durations_core,
    get_transition_waiting_times_core,
    load_log,
)
from tools.process_mining_core import ordered_events


FastIntent = Literal[
    "concept",
    "overview",
    "activity_frequency",
    "longest_wait",
    "slowest_case",
    "rework",
    "terminal_outcomes",
    "transition_wait",
    "attribute_comparison",
]


@dataclass(frozen=True)
class DeterministicAnswer:
    intent: FastIntent
    summary: str
    tool_name: str | None = None
    evidence_key: str | None = None
    payload: Any = None
    evidence_refs: list[EvidenceRef] = field(default_factory=list)


_CONCEPTS = {
    "rework": (
        "Rework means repeating work that was already performed. In an event log, it usually appears as the same activity occurring more than once or a case returning to an earlier step.",
        "Nacharbeit bedeutet, bereits ausgeführte Arbeit zu wiederholen. Im Ereignisprotokoll zeigt sie sich meist durch wiederholte Aktivitäten oder die Rückkehr zu einem früheren Schritt.",
    ),
    "bottleneck": (
        "A bottleneck is a step or handoff that limits how quickly work can move through the process. A long wait is a useful signal, but it does not by itself prove the cause.",
        "Ein Engpass ist ein Schritt oder eine Übergabe, die den Arbeitsfluss verlangsamt. Eine lange Wartezeit ist ein Hinweis, beweist aber allein noch keine Ursache.",
    ),
    "variant": (
        "A process variant is one distinct sequence of activities followed by one or more cases.",
        "Eine Prozessvariante ist eine bestimmte Reihenfolge von Aktivitäten, die ein oder mehrere Vorgänge durchlaufen.",
    ),
    "case": (
        "A case is one item moving through the process, such as one order, application, ticket, or invoice.",
        "Ein Vorgang ist ein einzelnes Element im Prozess, zum Beispiel eine Bestellung, ein Antrag, ein Ticket oder eine Rechnung.",
    ),
    "cycle time": (
        "Cycle time is the elapsed time from the first recorded activity of a case to its last recorded activity.",
        "Die Durchlaufzeit ist die Zeit zwischen der ersten und der letzten aufgezeichneten Aktivität eines Vorgangs.",
    ),
    "waiting time": (
        "Waiting time is the elapsed time between two consecutive recorded activities in the same case.",
        "Die Wartezeit ist die Zeit zwischen zwei aufeinanderfolgenden aufgezeichneten Aktivitäten desselben Vorgangs.",
    ),
}

def answer_deterministically(
    question: str,
    *,
    event_log_path: str | Path,
    log_id: str,
    source_filename: str,
    language: str = "English",
    process_context_summary: str | None = None,
    process_context_source: str | None = None,
) -> DeterministicAnswer | None:
    normalized = " ".join(question.casefold().strip().split())
    concept = _concept_key(normalized)
    if concept is not None:
        return DeterministicAnswer(
            intent="concept",
            summary=_CONCEPTS[concept][1 if language == "German" else 0],
        )
    comparison = compare_from_question(
        normalized,
        event_log_path=event_log_path,
        language=language,
    )
    if comparison is not None:
        return _event_answer(
            "attribute_comparison",
            comparison.summary,
            "compare_attribute_metrics",
            comparison.payload,
            log_id,
            source_filename,
        )
    transition = _transition_wait_answer(
        normalized,
        event_log_path=event_log_path,
        log_id=log_id,
        source_filename=source_filename,
        language=language,
    )
    if transition is not None:
        return transition
    intent = _event_intent(normalized)
    if intent is None:
        terminal_labels = tuple(
            ordered_events(load_log(event_log_path))
            .groupby("case_id", sort=False)
            .tail(1)["activity"]
            .astype(str)
            .unique()
        )
        requested_outcome = best_label_match(normalized, terminal_labels)
        if requested_outcome and asks_cause(normalized):
            return _terminal_cause_boundary(
                requested_outcome,
                event_log_path=event_log_path,
                log_id=log_id,
                source_filename=source_filename,
                language=language,
            )
        if re.search(r"\b(how many|final|terminal|ended|outcomes?|status|wie viele|endstatus)\b", normalized) and requested_outcome:
            intent = "terminal_outcomes"
        elif asks_interpretation(normalized) or requires_dedicated_route(normalized):
            return None
        else:
            return None

    if intent == "overview":
        frame = ordered_events(load_log(event_log_path))
        top_activities = frame["activity"].astype(str).value_counts().head(4).index.tolist()
        start_activities = (
            frame.groupby("case_id", sort=False).head(1)["activity"]
            .astype(str).value_counts().head(3).index.tolist()
        )
        final_activities = (
            frame.groupby("case_id", sort=False).tail(1)["activity"]
            .astype(str).value_counts().head(3).index.tolist()
        )
        variants = Counter(
            tuple(group["activity"].astype(str))
            for _, group in frame.groupby("case_id", sort=False)
        )
        primary_path, primary_path_case_count = sorted(
            variants.items(), key=lambda item: (-item[1], item[0])
        )[0]
        payload = {
            "case_count": int(frame["case_id"].nunique()),
            "event_count": len(frame),
            "activity_count": int(frame["activity"].nunique()),
            "top_activities": top_activities,
            "start_activities": start_activities,
            "final_activities": final_activities,
            "primary_path": list(primary_path),
            "primary_path_case_count": primary_path_case_count,
        }
        shown_path = " -> ".join(primary_path[:6]) + (" -> ..." if len(primary_path) > 6 else "")
        trusted_context = (
            process_context_summary.strip()
            if process_context_source in {"user", "ai"}
            and process_context_summary
            and not process_context_summary.casefold().startswith(
                "process context has not been inferred"
            )
            else ""
        )
        if trusted_context:
            context = (
                f"{trusted_context.rstrip('.')}."
                if process_context_source == "user"
                else f"Likely context inferred from the labels: {trusted_context.rstrip('.')}."
            )
        else:
            endings = (
                final_activities[0]
                if len(final_activities) == 1
                else f"{', '.join(final_activities[:-1])} or {final_activities[-1]}"
            )
            context = (
                "Based on the activity labels, this appears to track work that most often starts with "
                f"{start_activities[0]} and ends as {endings}."
            )
        summary = (
            context + " "
            + f"The most common recorded flow is {shown_path}, followed by {primary_path_case_count:,} of "
            f"{payload['case_count']:,} cases. The log contains {payload['event_count']:,} events across "
            f"{payload['activity_count']:,} activities. "
            "The first sentence is an interpretation of the labels; the counts and flow are recorded facts."
            if language != "German"
            else f"Diese Arbeitsdatei enthält {payload['case_count']:,} Vorgänge, {payload['event_count']:,} Ereignisse und {payload['activity_count']:,} Aktivitäten."
        )
        return _event_answer(intent, summary, "get_log_overview", payload, log_id, source_filename)

    if intent == "activity_frequency":
        rows = get_activity_statistics_core(event_log_path)
        if not rows:
            return None
        top = rows[0]
        summary = (
            f"The most frequent activity is {top['activity']} with {int(top['count']):,} events."
            if language != "German"
            else f"Die häufigste Aktivität ist {top['activity']} mit {int(top['count']):,} Ereignissen."
        )
        if _asks_next_check(normalized):
            summary += (
                f" Check the transitions immediately after {top['activity']} first."
                if language != "German"
                else f" Prüfen Sie zuerst die Übergänge direkt nach {top['activity']}."
            )
        return _event_answer(intent, summary, "get_activity_statistics", rows, log_id, source_filename, top["count"])

    if intent == "longest_wait":
        rows = get_average_waiting_times_core(event_log_path)
        if not rows:
            return None
        top = rows[0]
        wait = _duration(float(top["waiting_hours"]), language)
        summary = (
            f"The longest average wait is between {top['transition'].replace(' -> ', ' and ')}: {wait} across {int(top['case_count']):,} cases. This identifies the slowest handoff, not its cause."
            if language != "German"
            else f"Die längste durchschnittliche Wartezeit liegt zwischen {top['transition'].replace(' -> ', ' und ')}: {wait} bei {int(top['case_count']):,} Vorgängen. Das zeigt die langsamste Übergabe, nicht ihre Ursache."
        )
        if _asks_next_check(normalized) and top.get("max_wait_case_id") is not None:
            longest = _duration(float(top["max_waiting_hours"]), language)
            summary += (
                f" Inspect case {top['max_wait_case_id']} first; its wait on this handoff was {longest}."
                if language != "German"
                else f" Prüfen Sie zuerst Vorgang {top['max_wait_case_id']}; seine Wartezeit an dieser Übergabe betrug {longest}."
            )
        return _event_answer(intent, summary, "get_average_waiting_times", rows, log_id, source_filename, top["waiting_hours"])

    if intent == "slowest_case":
        rows = get_case_durations_core(event_log_path)
        if not rows:
            return None
        top = max(rows, key=lambda row: float(row["duration_hours"]))
        duration = _duration(float(top["duration_hours"]), language)
        summary = (
            f"Case {top['case_id']} has the longest recorded duration: {duration}."
            if language != "German"
            else f"Vorgang {top['case_id']} hat die längste aufgezeichnete Durchlaufzeit: {duration}."
        )
        return _event_answer(intent, summary, "get_case_durations", rows, log_id, source_filename, top["duration_hours"], case_id=str(top["case_id"]))

    if intent == "rework":
        rows = detect_rework_loops_core(event_log_path)
        counts = Counter(
            repeated["activity"]
            for row in rows
            for repeated in row["repeated_activities"]
            for _ in range(int(repeated["count"]) - 1)
        )
        if not counts:
            summary = (
                "No repeated activities were detected in the current log."
                if language != "German"
                else "In der aktuellen Arbeitsdatei wurden keine wiederholten Aktivitäten erkannt."
            )
        else:
            activity, repeats = counts.most_common(1)[0]
            display_activity = " ".join(str(activity).split())
            affected_ids = [
                row["case_id"]
                for row in rows
                if any(item["activity"] == activity for item in row["repeated_activities"])
            ]
            summary = (
                f"Rework is concentrated at {display_activity}: {repeats:,} extra repetitions across {len(affected_ids):,} affected cases. Repetition can be expected work, so review the affected cases before treating it as a problem."
                if language != "German"
                else f"Nacharbeit konzentriert sich auf {display_activity}: {repeats:,} zusätzliche Wiederholungen in {len(affected_ids):,} betroffenen Vorgängen. Wiederholungen können vorgesehen sein; prüfen Sie daher zuerst die betroffenen Vorgänge."
            )
            if _asks_next_check(normalized) and affected_ids:
                shown = ", ".join(affected_ids[:3])
                summary += (
                    f" Inspect affected cases {shown} first."
                    if language != "German"
                    else f" Prüfen Sie zuerst die betroffenen Vorgänge {shown}."
                )
        return _event_answer(
            intent, summary, "detect_repeated_activities", rows,
            log_id, source_filename, len(affected_ids) if counts else 0,
        )

    frame = ordered_events(load_log(event_log_path))
    final_rows = frame.groupby("case_id", sort=False).tail(1)
    counts = final_rows["activity"].value_counts().to_dict()
    requested = _requested_outcome(normalized, counts)
    if requested is not None:
        count = int(counts[requested])
        summary = (
            f"{count:,} cases ended as {requested}. This is the final recorded activity, not proof of the cause."
            if language != "German"
            else f"{count:,} Vorgänge endeten mit {requested}. Das ist die letzte aufgezeichnete Aktivität und kein Nachweis der Ursache."
        )
        if _asks_next_check(normalized):
            affected_ids = final_rows.loc[
                final_rows["activity"].eq(requested), "case_id"
            ].astype(str).head(3).tolist()
            if affected_ids:
                shown = ", ".join(affected_ids)
                summary += (
                    f" Inspect cases {shown} first."
                    if language != "German"
                    else f" Prüfen Sie zuerst die Vorgänge {shown}."
                )
    else:
        distribution = ", ".join(f"{activity}: {int(count):,}" for activity, count in counts.items())
        summary = (
            f"Final recorded outcomes are {distribution}."
            if language != "German"
            else f"Die zuletzt aufgezeichneten Ergebnisse sind {distribution}."
        )
    return _event_answer(intent, summary, "get_terminal_outcomes", counts, log_id, source_filename, sum(counts.values()))


def _transition_wait_answer(
    question: str,
    *,
    event_log_path: str | Path,
    log_id: str,
    source_filename: str,
    language: str,
) -> DeterministicAnswer | None:
    if not re.search(
        r"\b(wait|waiting|slow|slower|delay|handoff|bottleneck|"
        r"warte|langsam|verz[oö]ger|engpass)\b",
        question,
    ):
        return None
    frame = ordered_events(load_log(event_log_path))
    labels = sorted(frame["activity"].astype(str).unique(), key=lambda value: (-len(value), value))
    mentioned = [
        label for label in labels
        if re.search(rf"(?<!\w){re.escape(label.casefold())}(?!\w)", question)
    ]
    waits = get_average_waiting_times_core(event_log_path)
    if not mentioned or not waits:
        return None

    def transition_labels(row: dict[str, Any]) -> tuple[str, str]:
        left, right = str(row["transition"]).split(" -> ", 1)
        return left, right

    mentioned_set = set(mentioned)
    candidates = [
        row for row in waits
        if set(transition_labels(row)).issubset(mentioned_set)
    ] if len(mentioned_set) >= 2 else []
    if not candidates:
        candidates = [
            row for row in waits
            if mentioned_set.intersection(transition_labels(row))
        ]
    if not candidates:
        return None
    selected = candidates[0]
    source, target = transition_labels(selected)
    detail = get_transition_waiting_times_core(source, target, event_log_path)
    if not detail.get("per_case_waiting_times"):
        return None
    average = _duration(float(selected["waiting_hours"]), language)
    minimum = _duration(float(detail["min_waiting_hours"]), language)
    maximum = _duration(float(detail["max_waiting_hours"]), language)
    rank = next(index for index, row in enumerate(waits, start=1) if row is selected)
    cause_boundary = asks_cause(question)
    if language == "German":
        summary = (
            f"Zwischen {source} und {target} beträgt die aufgezeichnete Wartezeit im Durchschnitt {average} "
            f"bei {int(selected['case_count']):,} Vorgängen (Spanne: {minimum} bis {maximum}). "
            + (f"Dies ist die längste durchschnittliche Wartezeit unter {len(waits):,} aufgezeichneten Verbindungen. " if rank == 1 else "")
            + ("Die Arbeitsdatei bestätigt die Verzögerung, zeichnet ihre Ursache aber nicht auf. " if cause_boundary else "")
        )
    else:
        summary = (
            f"The recorded wait from {source} to {target} averages {average} across "
            f"{int(selected['case_count']):,} cases (range: {minimum} to {maximum}). "
            + (f"It is the longest average wait among {len(waits):,} recorded handoffs. " if rank == 1 else "")
            + ("The log confirms the delay but does not record its cause. " if cause_boundary else "")
        )
    longest = max(
        detail["per_case_waiting_times"],
        key=lambda row: (float(row["waiting_hours"]), str(row["case_id"])),
    )
    summary += (
        f"Check case {longest['case_id']} first; its wait was {_duration(float(longest['waiting_hours']), language)}."
        if language != "German"
        else f"Prüfen Sie zuerst Vorgang {longest['case_id']}; seine Wartezeit betrug {_duration(float(longest['waiting_hours']), language)}."
    )
    payload = {
        **detail,
        "case_count": int(selected["case_count"]),
        "handoff_rank_by_average_wait": rank,
        "recorded_handoff_count": len(waits),
    }
    evidence_id = f"fast-{sha256(f'{log_id}|transition_wait|{source}|{target}'.encode()).hexdigest()[:12]}"
    references = [EvidenceRef(
        evidence_id=evidence_id,
        source_type="event_log",
        label=f"Recorded wait from {source} to {target}",
        source_log_id=log_id,
        source_filename=source_filename,
        case_id=str(longest["case_id"]),
        source_row_number=longest.get("to_source_row_number"),
        value=float(selected["waiting_hours"]),
    )]
    return DeterministicAnswer(
        intent="transition_wait",
        summary=summary.strip(),
        tool_name="get_transition_waiting_times",
        evidence_key="transition_wait",
        payload=payload,
        evidence_refs=references,
    )


def _terminal_cause_boundary(
    outcome: str,
    *,
    event_log_path: str | Path,
    log_id: str,
    source_filename: str,
    language: str,
) -> DeterministicAnswer:
    frame = ordered_events(load_log(event_log_path))
    final_rows = frame.groupby("case_id", sort=False).tail(1)
    count = int(final_rows["activity"].eq(outcome).sum())
    total = int(final_rows["case_id"].nunique())
    summary = (
        f"{count:,} of {total:,} cases ended as {outcome}. The log confirms the recorded outcome but does not record why it happened. Compare attributes and earlier paths for these cases before treating any association as a cause."
        if language != "German"
        else f"{count:,} von {total:,} Vorgängen endeten mit {outcome}. Die Arbeitsdatei bestätigt das Ergebnis, zeichnet die Ursache aber nicht auf."
    )
    payload = {"outcome": outcome, "case_count": count, "total_case_count": total}
    return _event_answer(
        "terminal_outcomes", summary, "get_terminal_outcomes", payload,
        log_id, source_filename, count,
    )


def _concept_key(question: str) -> str | None:
    if not re.search(r"\b(what is|what does|explain|define|meaning|was ist|erkläre|bedeutet)\b", question):
        return None
    aliases = {
        "rework": ("rework", "nacharbeit"),
        "bottleneck": ("bottleneck", "engpass"),
        "variant": ("variant", "variante"),
        "case": ("case", "vorgang"),
        "cycle time": ("cycle time", "throughput time", "durchlaufzeit"),
        "waiting time": ("waiting time", "wartezeit"),
    }
    return next((key for key, terms in aliases.items() if any(term in question for term in terms)), None)


def _event_intent(question: str) -> FastIntent | None:
    if asks_log_overview(question):
        return "overview"
    patterns: tuple[tuple[FastIntent, str], ...] = (
        ("overview", r"\b(what does this log show|summari[sz]e (?:this|the) log|log overview|was zeigt (?:diese|die) arbeitsdatei)\b"),
        ("activity_frequency", r"\b(most (?:frequent|common) activit|activity appears most|häufigste aktivität)"),
        ("longest_wait", r"\b(longest wait|wait(?:ing)? longest|where is work waiting|slowest handoff|bottleneck|längste wartezeit|größte verzögerung|engpass)\b"),
        ("slowest_case", r"\b(slowest case|longest case|case takes longest|longest duration|langsamste[rn]? vorgang|längste durchlaufzeit)\b"),
        ("rework", r"\b(where is rework|most rework|repeated most|which (?:step|activity).*(?:repeat)|nacharbeit|wiederholt)\b"),
        ("terminal_outcomes", r"\b(final outcomes?|terminal outcomes?|how did (?:the )?cases end|final status|endergebnisse?|wie endeten|endstatusverteilung)\b"),
    )
    return next((intent for intent, pattern in patterns if re.search(pattern, question)), None)


def _requested_outcome(question: str, counts: dict[str, int]) -> str | None:
    return best_label_match(question, tuple(counts))


def _asks_next_check(question: str) -> bool:
    return bool(re.search(r"\b(inspect|check|look at|review|prüfen|ansehen)\b.*\b(first|zuerst)\b", question))


def _event_answer(
    intent: FastIntent,
    summary: str,
    tool_name: str,
    payload: Any,
    log_id: str,
    source_filename: str,
    value: Any = None,
    *,
    case_id: str | None = None,
) -> DeterministicAnswer:
    evidence_id = f"fast-{sha256(f'{log_id}|{intent}'.encode()).hexdigest()[:12]}"
    return DeterministicAnswer(
        intent=intent,
        summary=summary,
        tool_name=tool_name,
        evidence_key=intent,
        payload=payload,
        evidence_refs=[EvidenceRef(
            evidence_id=evidence_id,
            source_type="event_log",
            label=f"Deterministic {intent.replace('_', ' ')} result",
            source_log_id=log_id,
            source_filename=source_filename,
            case_id=case_id,
            value=value,
        )],
    )


def _duration(hours: float, language: str) -> str:
    if hours >= 48:
        value, unit = hours / 24, ("Tage" if language == "German" else "days")
    else:
        value, unit = hours, ("Stunden" if language == "German" else "hours")
    rounded = round(value, 1)
    return f"{int(rounded) if rounded.is_integer() else rounded:g} {unit}"
