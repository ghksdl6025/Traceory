import json
import math
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any

from pi_schemas.evidence import unsupported_number_tokens
from pi_schemas.grounded_claims import (
    GroundedClaim,
    GroundedClaimSet,
    GroundingIssue,
    GroundingValidationResult,
)
from pi_schemas.runtime_evidence import (
    RuntimeEvidenceCatalog,
    RuntimeEvidenceRecord,
)


def validate_grounded_claim_set(
    *,
    claim_set: GroundedClaimSet,
    evidence_catalog: RuntimeEvidenceCatalog,
) -> GroundingValidationResult:
    records_by_id: dict[str, RuntimeEvidenceRecord] = {}
    for record in evidence_catalog.records:
        records_by_id.setdefault(record.reference.evidence_id, record)

    issues: list[GroundingIssue] = []
    accepted: list[str] = []
    rejected: list[str] = []
    for claim in claim_set.claims:
        claim_issues: list[GroundingIssue] = []
        if claim.kind != "limitation":
            known = [records_by_id[item] for item in claim.evidence_ids if item in records_by_id]
            unknown = [item for item in claim.evidence_ids if item not in records_by_id]
            if not records_by_id:
                claim_issues.append(_issue(claim, "empty_catalog"))
            elif unknown:
                claim_issues.append(
                    _issue(claim, "unknown_evidence_id", evidence_ids=unknown)
                )
            if known:
                if not _scope_is_supported(claim, known):
                    claim_issues.append(_issue(claim, "scope_not_supported"))
                unsupported = sorted(
                    unsupported_number_tokens(
                        claim.text,
                        "\n".join(_evidence_support_text(record) for record in known),
                    )
                )
                if unsupported:
                    claim_issues.append(
                        _issue(
                            claim,
                            "unsupported_number",
                            unsupported_numbers=unsupported,
                        )
                    )
        issues.extend(claim_issues)
        if claim_issues:
            rejected.append(claim.claim_id)
        else:
            accepted.append(claim.claim_id)

    return GroundingValidationResult(
        is_valid=not rejected,
        issues=issues,
        accepted_claim_ids=accepted,
        rejected_claim_ids=rejected,
    )


def _scope_is_supported(
    claim: GroundedClaim,
    records: list[RuntimeEvidenceRecord],
) -> bool:
    source_types = {record.reference.source_type for record in records}
    if claim.scope == "current_process":
        return any(
            record.reference.source_type == "event_log"
            and record.origin in {"process_tool", "process_story", "custom_analysis"}
            for record in records
        )
    if claim.scope == "documented_policy":
        return any(
            record.reference.source_type == "process_documentation"
            and record.origin in {"process_documentation", "process_story"}
            for record in records
        )
    if claim.scope == "external_context":
        return any(
            record.reference.source_type == "external_web"
            and record.origin in {"external_web", "process_story"}
            for record in records
        )
    if claim.scope == "user_confirmation":
        return any(
            record.reference.source_type == "user_confirmation"
            and record.origin == "process_story"
            for record in records
        )
    if claim.scope == "cross_source_synthesis":
        return len(source_types) >= 2
    return False


def _evidence_support_text(record: RuntimeEvidenceRecord) -> str:
    values: list[Any] = [record.reference.label, record.reference.value]
    payload = record.payload if isinstance(record.payload, dict) else {}
    if record.origin == "process_tool":
        values.append(record.payload)
    elif record.origin == "process_documentation":
        values.extend([payload.get("text"), payload.get("heading")])
    elif record.origin == "process_story":
        for context in payload.get("contexts", []):
            if not isinstance(context, dict):
                continue
            values.extend(
                [
                    context.get("observed_fact"),
                    context.get("outcome_value"),
                    context.get("outcome_count"),
                    context.get("outcome_rate"),
                    context.get("limitations"),
                ]
            )
    elif record.origin == "custom_analysis":
        values.extend([payload.get("execution_result"), payload.get("output_summary")])
    elif record.origin == "external_web":
        values.extend(
            [
                payload.get("title"),
                payload.get("proof"),
                payload.get("snippet"),
                payload.get("limitations"),
            ]
        )
    return "\n".join(text for value in values if (text := _safe_json_text(value)))


def _safe_json_text(value: Any) -> str:
    safe = _safe_json_value(value)
    if safe is None:
        return ""
    if isinstance(safe, str):
        return safe
    return json.dumps(safe, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _safe_json_value(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, str):
        if "://" not in value and (
            PureWindowsPath(value).is_absolute() or PurePosixPath(value).is_absolute()
        ):
            return None
        return value
    if isinstance(value, list):
        return [safe for item in value if (safe := _safe_json_value(item)) is not None]
    if isinstance(value, dict):
        return {
            key: safe
            for key in sorted(value)
            if isinstance(key, str) and (safe := _safe_json_value(value[key])) is not None
        }
    return None


def _issue(
    claim: GroundedClaim,
    code: str,
    *,
    evidence_ids: list[str] | None = None,
    unsupported_numbers: list[str] | None = None,
) -> GroundingIssue:
    messages = {
        "unknown_evidence_id": "Claim cites evidence that is not available in the Runtime evidence catalog.",
        "scope_not_supported": "The cited evidence types do not support this claim scope.",
        "unsupported_number": "Claim contains numeric values that are not present in the cited evidence.",
        "empty_catalog": "The Runtime evidence catalog is empty and cannot support this claim.",
    }
    return GroundingIssue(
        severity="error",
        code=code,
        claim_id=claim.claim_id,
        message=messages[code],
        evidence_ids=evidence_ids or [],
        unsupported_numbers=unsupported_numbers or [],
    )
