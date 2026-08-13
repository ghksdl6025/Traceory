"""Deterministic terminal-outcome observations for a Process Story."""

from hashlib import sha256
from typing import Literal

import pandas as pd

from pi_schemas.evidence import EvidenceRef
from process_app.schemas.api_process_story import (
    ConfidenceAssessment,
    ProcessFinding,
    ProcessStory,
    StoryBusinessContext,
    TerminalOutcomeSummary,
    TerminalOutcomeValue,
)
from tools.process_mining_core import ordered_events


MAX_OUTCOME_EVIDENCE_REFS = 5


def terminal_outcome_summary(
    work: pd.DataFrame,
    total_case_count: int,
) -> TerminalOutcomeSummary:
    """Count each case's final recorded activity without interpreting its meaning."""
    terminal_rows = ordered_events(work).groupby("case_id", sort=False).tail(1).copy()
    terminal_rows["case_id"] = terminal_rows["case_id"].astype(str)
    terminal_rows["_normalized_outcome"] = (
        terminal_rows["activity"].astype(str).str.strip().str.casefold()
    )
    values = []
    for _, rows in terminal_rows.groupby("_normalized_outcome", sort=False):
        rows = rows.sort_values(["case_id", "timestamp"], kind="stable")
        label = str(rows.iloc[0]["activity"]).strip()
        case_ids = sorted(set(rows["case_id"]))
        values.append(TerminalOutcomeValue(
            value=label,
            count=len(case_ids),
            rate=len(case_ids) / total_case_count if total_case_count else 0,
            affected_item_ids=case_ids,
            source_evidence_refs=_terminal_evidence_refs(rows, "terminal-outcome"),
        ))
    return TerminalOutcomeSummary(
        values=sorted(values, key=lambda item: (-item.count, item.value.casefold()))
    )


def outcome_findings(
    story: ProcessStory,
    work: pd.DataFrame,
    context: StoryBusinessContext,
) -> list[ProcessFinding]:
    """Classify final events using explicitly recorded business-context assumptions."""
    dated = work.dropna(subset=["timestamp"]).copy()
    if dated.empty:
        return []
    terminal_rows = ordered_events(dated).groupby("case_id", sort=False).tail(1).copy()
    terminal_rows["case_id"] = terminal_rows["case_id"].astype(str)
    if context.source == "ai" and context.confidence != "high":
        return []
    # AI may suggest likely completion labels, but that does not make every
    # other final activity unresolved. Only an explicit non-AI context may
    # create an unresolved finding.
    completion = set(context.completion_activities) if context.source != "ai" else set()
    negative = set(context.negative_outcome_activities)
    findings = []
    if negative:
        negative_rows = terminal_rows[terminal_rows["activity"].isin(negative)]
        if not negative_rows.empty:
            findings.append(_terminal_finding(
                story,
                negative_rows,
                context,
                finding_type="negative_outcome",
                title=f"Check negative outcomes: {', '.join(sorted(negative))}",
                title_de=f"Negative Ergebnisse prüfen: {', '.join(sorted(negative))}",
                limitation="Outcome meaning was inferred from the activity labels and may need business context.",
            ))
    if completion:
        unresolved_rows = terminal_rows[~terminal_rows["activity"].isin(completion | negative)]
        if not unresolved_rows.empty:
            findings.append(_terminal_finding(
                story,
                unresolved_rows,
                context,
                finding_type="unresolved",
                title="Check items unresolved at the end of this data",
                title_de="Am Datenende ungelöste Vorgänge prüfen",
                limitation="These items may include work that was still legitimately in progress when the data ended.",
            ))
    return findings


def _terminal_finding(
    story: ProcessStory,
    rows: pd.DataFrame,
    context: StoryBusinessContext,
    *,
    finding_type: Literal["negative_outcome", "unresolved"],
    title: str,
    title_de: str,
    limitation: str,
) -> ProcessFinding:
    case_ids = sorted(set(rows["case_id"].astype(str)))
    activities = sorted(set(rows["activity"].astype(str)))
    confidence_score = {"low": 0.5, "medium": 0.7, "high": 0.9}[context.confidence]
    affected_share = len(case_ids) / story.scope.case_count if story.scope.case_count else 0
    rank_score = round(0.8 * affected_share + 0.2 * confidence_score, 6)
    return ProcessFinding(
        finding_id=f"{finding_type}-{sha256('|'.join(activities).encode()).hexdigest()[:12]}",
        finding_type=finding_type,
        title=title,
        title_de=title_de,
        observed_fact=(
            f"{len(case_ids)} items ({affected_share:.1%}) ended at "
            f"{', '.join(activities)} in the uploaded data."
        ),
        observed_fact_de=(
            f"{len(case_ids)} Vorgänge ({affected_share:.1%}) endeten in den hochgeladenen Daten bei "
            f"{', '.join(activities)}."
        ),
        severity=_severity(rank_score),
        rank_score=rank_score,
        confidence=ConfidenceAssessment(
            level=context.confidence,
            score=confidence_score,
            reasons=[context.reasoning],
        ),
        affected_case_count=len(case_ids),
        affected_case_ids=case_ids,
        stage_ids=[stage.stage_id for stage in story.stages if stage.label in activities],
        evidence_refs=_terminal_evidence_refs(rows, finding_type),
        limitations=[
            limitation,
            "This observation describes the final recorded event; it does not establish a cause.",
        ],
    )


def _terminal_evidence_refs(rows: pd.DataFrame, evidence_prefix: str) -> list[EvidenceRef]:
    references = []
    ordered_rows = rows.sort_values(["case_id", "timestamp"], kind="stable")
    for _, row in ordered_rows.head(MAX_OUTCOME_EVIDENCE_REFS).iterrows():
        case_id = str(row["case_id"])
        activity = str(row["activity"])
        evidence_hash = sha256(f"{case_id}|{activity}".encode()).hexdigest()[:10]
        references.append(EvidenceRef(
            evidence_id=f"{evidence_prefix}-event-{evidence_hash}",
            source_type="event_log",
            label=f"{case_id} ended at {activity}",
            source_log_id=_optional_string(row.get("source_log_id")),
            case_id=case_id,
            source_filename=_optional_string(row.get("source_file")),
            source_row_number=_optional_int(row.get("source_row_number")),
            event_index=_optional_int(row.get("_source_order")),
            value=activity,
        ))
    return references


def _severity(rank_score: float) -> str:
    if rank_score >= 0.70:
        return "urgent"
    if rank_score >= 0.35:
        return "important"
    return "notice"


def _optional_string(value) -> str | None:
    return str(value) if pd.notna(value) else None


def _optional_int(value) -> int | None:
    try:
        return int(value) if pd.notna(value) else None
    except (TypeError, ValueError):
        return None
