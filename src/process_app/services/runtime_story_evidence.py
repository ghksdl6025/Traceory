from typing import Any

from pi_schemas.evidence import EvidenceRef
from pi_schemas.runtime_evidence import RuntimeEvidenceCatalog, RuntimeEvidenceRecord
from process_app.schemas.api_process_story import ProcessFinding, ProcessStory


_ROLE_ORDER = (
    "active_finding",
    "active_case",
    "active_stage",
    "priority_finding",
    "question_context",
)


def build_selected_story_evidence_catalog(
    *,
    story: ProcessStory,
    active_stage_id: str | None = None,
    active_finding_id: str | None = None,
    active_case_id: str | None = None,
    include_all_findings: bool = False,
) -> RuntimeEvidenceCatalog:
    explicit_selection = any(
        value is not None
        for value in (active_stage_id, active_finding_id, active_case_id)
    )
    priority_finding_id = None if explicit_selection else story.priority_finding_id
    records_by_id: dict[str, dict[str, Any]] = {}
    finding_ref_count = stage_ref_count = case_ref_count = 0

    for finding in story.findings:
        finding_roles = []
        if finding.finding_id == active_finding_id:
            finding_roles.append("active_finding")
        if active_stage_id is not None and active_stage_id in finding.stage_ids:
            finding_roles.append("active_stage")
        if finding.finding_id == priority_finding_id:
            finding_roles.append("priority_finding")
        if include_all_findings:
            finding_roles.append("question_context")

        context = _finding_context(finding)
        for reference in getattr(finding, "evidence_refs", []):
            if not isinstance(reference, EvidenceRef):
                continue
            roles = list(finding_roles)
            if active_case_id is not None and reference.case_id == active_case_id:
                roles.append("active_case")
                case_ref_count += 1
            if not roles:
                continue
            if "active_finding" in roles:
                finding_ref_count += 1
            if "active_stage" in roles:
                stage_ref_count += 1
            _add_reference(
                records_by_id,
                reference=reference,
                roles=roles,
                context=context,
                context_key=("finding", finding.finding_id),
            )

    terminal_summary = getattr(story, "terminal_outcome_summary", None)
    if terminal_summary is not None and (active_case_id is not None or include_all_findings):
        for index, outcome in enumerate(terminal_summary.values):
            context = {
                "context_type": "terminal_outcome",
                "outcome_value": outcome.value,
                "outcome_count": outcome.count,
                "outcome_rate": outcome.rate,
            }
            for reference in outcome.source_evidence_refs:
                if active_case_id is not None and reference.case_id != active_case_id:
                    continue
                if active_case_id is not None:
                    case_ref_count += 1
                _add_reference(
                    records_by_id,
                    reference=reference,
                    roles=["active_case"] if active_case_id is not None else ["question_context"],
                    context=context,
                    context_key=("terminal_outcome", index),
                )

    warnings = []
    if active_finding_id is not None and finding_ref_count == 0:
        warnings.append(
            "Selected Process Story finding has no referenceable evidence."
        )
    if active_stage_id is not None and stage_ref_count == 0:
        warnings.append(
            "Selected Process Story stage has no referenceable finding evidence."
        )
    if active_case_id is not None and case_ref_count == 0:
        warnings.append(
            "Selected Process Story case has no matching evidence references."
        )

    records = []
    for entry in records_by_id.values():
        roles = [role for role in _ROLE_ORDER if role in entry["roles"]]
        records.append(
            RuntimeEvidenceRecord(
                reference=entry["reference"].model_copy(deep=True),
                origin="process_story",
                tool_name="process_story_selection",
                evidence_key="process_story_evidence",
                payload={
                    "journey_id": story.journey_id,
                    "generated_log_id": story.generated_log_id,
                    "selection_roles": roles,
                    "contexts": entry["contexts"],
                    "reference": entry["reference"].model_dump(mode="json"),
                },
            )
        )
    return RuntimeEvidenceCatalog(records=records, warnings=warnings)


def _finding_context(finding: ProcessFinding) -> dict[str, Any]:
    return {
        "context_type": "finding",
        "finding_id": finding.finding_id,
        "finding_type": finding.finding_type,
        "title": finding.title,
        "observed_fact": finding.observed_fact,
        "limitations": list(getattr(finding, "limitations", [])),
    }


def _add_reference(
    records_by_id: dict[str, dict[str, Any]],
    *,
    reference: EvidenceRef,
    roles: list[str],
    context: dict[str, Any],
    context_key: tuple[str, Any],
) -> None:
    entry = records_by_id.setdefault(
        reference.evidence_id,
        {
            "reference": reference,
            "roles": set(),
            "contexts": [],
            "context_keys": set(),
        },
    )
    entry["roles"].update(roles)
    if context_key not in entry["context_keys"]:
        entry["context_keys"].add(context_key)
        entry["contexts"].append(context)
