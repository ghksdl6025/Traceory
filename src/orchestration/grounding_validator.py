import json
import math
import re
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any, NamedTuple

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
                unsupported = sorted(_unsupported_numeric_claim_tokens(claim.text, known))
                if unsupported:
                    claim_issues.append(
                        _issue(
                            claim,
                            "unsupported_number",
                            unsupported_numbers=unsupported,
                        )
                    )
                if _has_unsupported_row_relationship(claim, known):
                    claim_issues.append(_issue(claim, "unsupported_relationship"))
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
        values.append(payload.get("source_attributes"))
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


class _NumericFact(NamedTuple):
    token: str
    raw_value: float
    normalized_value: float
    dimension: str


_NUMBER_WITH_UNIT = re.compile(
    r"(?<![\w-])(?P<number>\d+(?:[.,]\d+)?)"
    r"(?:(?P<percent>%)|\s*(?:-|\s)\s*(?P<unit>seconds?|minutes?|hours?|days?|weeks?|"
    r"sekunden?|minuten?|stunden?|tage?|wochen?|cases?|orders?|items?|events?|rows?|"
    r"occurrences?|transitions?|applications?|tickets?|requests?))?(?![\w-])",
    re.IGNORECASE,
)
_DURATION_FACTORS = {
    "second": 1.0, "seconds": 1.0, "sekunde": 1.0, "sekunden": 1.0,
    "minute": 60.0, "minutes": 60.0, "minuten": 60.0,
    "hour": 3600.0, "hours": 3600.0, "stunde": 3600.0, "stunden": 3600.0,
    "day": 86400.0, "days": 86400.0, "tag": 86400.0, "tage": 86400.0,
    "week": 604800.0, "weeks": 604800.0, "woche": 604800.0, "wochen": 604800.0,
}
_COUNT_UNITS = {
    "case", "cases", "order", "orders", "item", "items", "event", "events",
    "row", "rows", "occurrence", "occurrences", "transition", "transitions",
    "application", "applications", "ticket", "tickets", "request", "requests",
}
_IDENTIFIER_CONTEXT = re.compile(
    r"\b(?:case|order|ticket|invoice|application|request|item)s?\s+"
    r"(?:\d+(?:[.,]\d+)?\s*(?:,|and)\s*)*$",
    re.IGNORECASE,
)
_IGNORED_NUMERIC_PATH_PARTS = {
    "similarity", "source_row_number", "event_index", "rank", "score",
    "implementation_sha256", "content_hash", "url", "limitations",
}


def _unsupported_numeric_claim_tokens(
    claim_text: str,
    records: list[RuntimeEvidenceRecord],
) -> set[str]:
    facts = [fact for record in records for fact in _evidence_numeric_facts(record)]
    return {
        mention.token
        for mention in _numeric_mentions(claim_text)
        if not any(_numeric_fact_matches(mention, fact) for fact in facts)
    }


def _evidence_numeric_facts(record: RuntimeEvidenceRecord) -> list[_NumericFact]:
    values: list[tuple[Any, tuple[str, ...]]] = [
        (record.reference.value, ("reference_value",)),
    ]
    payload = record.payload if isinstance(record.payload, dict) else {}
    if record.origin == "process_tool":
        values.append((record.payload, ("payload",)))
    elif record.origin == "process_documentation":
        values.extend((payload.get(key), (key,)) for key in ("text", "heading"))
    elif record.origin == "process_story":
        for context in payload.get("contexts", []):
            if isinstance(context, dict):
                values.extend(
                    (context.get(key), (key,))
                    for key in ("observed_fact", "outcome_count", "outcome_rate")
                )
    elif record.origin == "custom_analysis":
        values.extend((payload.get(key), (key,)) for key in ("execution_result", "output_summary"))
    elif record.origin == "external_web":
        values.extend((payload.get(key), (key,)) for key in ("title", "proof", "snippet"))
    return [fact for value, path in values for fact in _numeric_facts(value, path)]


def _numeric_facts(value: Any, path: tuple[str, ...]) -> list[_NumericFact]:
    if value is None or isinstance(value, bool):
        return []
    if any(part.casefold() in _IGNORED_NUMERIC_PATH_PARTS for part in path):
        return []
    if isinstance(value, dict):
        return [
            fact
            for key, item in value.items()
            for fact in _numeric_facts(item, (*path, str(key)))
        ]
    if isinstance(value, list):
        return [fact for item in value for fact in _numeric_facts(item, path)]
    if isinstance(value, (int, float)) and math.isfinite(value):
        return [_fact_from_scalar(str(value), float(value), path)]
    if isinstance(value, str):
        if _path_dimension(path) == "identifier":
            try:
                number = float(value.replace(",", "."))
            except ValueError:
                return []
            return [_NumericFact(value, number, number, "identifier")]
        return _numeric_mentions(value)
    return []


def _numeric_mentions(text: str) -> list[_NumericFact]:
    facts = []
    for match in _NUMBER_WITH_UNIT.finditer(text):
        token = match.group("number") + (match.group("percent") or "")
        try:
            number = float(match.group("number").replace(",", "."))
        except ValueError:
            continue
        unit = (match.group("unit") or "").casefold()
        if match.group("percent") == "%":
            facts.append(_NumericFact(token, number, number / 100, "percent"))
        elif unit in _DURATION_FACTORS:
            facts.append(_NumericFact(token, number, number * _DURATION_FACTORS[unit], "duration"))
        elif unit in _COUNT_UNITS:
            facts.append(_NumericFact(token, number, number, "count"))
        elif _IDENTIFIER_CONTEXT.search(text[:match.start()]):
            facts.append(_NumericFact(token, number, number, "identifier"))
        else:
            facts.append(_NumericFact(token, number, number, "number"))
    return facts


def _fact_from_scalar(token: str, number: float, path: tuple[str, ...]) -> _NumericFact:
    dimension, factor = _path_dimension(path, with_factor=True)
    normalized = number * factor if dimension == "duration" else number
    return _NumericFact(token, number, normalized, dimension)


def _path_dimension(path: tuple[str, ...], *, with_factor: bool = False):
    key = "_".join(path).casefold()
    last = path[-1].casefold() if path else ""
    if last.endswith("_id") or last.endswith("_ids") or last in {"id", "ids", "case_id"}:
        result = ("identifier", 1.0)
    else:
        duration = next(
            ((unit, factor) for unit, factor in _DURATION_FACTORS.items() if re.search(rf"(?:^|_){unit}(?:$|_)", key)),
            None,
        )
        if duration:
            result = ("duration", duration[1])
        elif re.search(r"(?:^|_)(?:rate|ratio|share|percent|percentage)(?:$|_)", key):
            result = ("percent", 1.0)
        elif re.search(r"(?:^|_)(?:count|counts|total|number_of|occurrences?|cases?|orders?|items?|events?|rows?|transitions?|applications?|tickets?|requests?)(?:$|_)", key):
            result = ("count", 1.0)
        else:
            result = ("number", 1.0)
    return result if with_factor else result[0]


def _numeric_fact_matches(claim: _NumericFact, evidence: _NumericFact) -> bool:
    if claim.dimension == "number":
        return any(math.isclose(claim.raw_value, value) for value in (evidence.raw_value, evidence.normalized_value))
    if claim.dimension != evidence.dimension:
        return False
    return math.isclose(claim.normalized_value, evidence.normalized_value)


def _has_unsupported_row_relationship(
    claim: GroundedClaim,
    records: list[RuntimeEvidenceRecord],
) -> bool:
    """Reject label/value combinations that never coexist in a cited evidence row."""
    text = claim.text.casefold()
    stated_numbers = _numeric_mentions(text)
    if not stated_numbers:
        return False
    for record in records:
        rows = list(_dictionary_rows(record.payload))
        if len(rows) < 2:
            continue
        row_values = [(_row_strings(row), _numeric_facts(row, ("row",))) for row in rows]
        mentioned_labels = {
            label
            for strings, _ in row_values
            for label in strings
            if len(label) >= 2 and label in text
        }
        if not mentioned_labels:
            continue
        identifier_labels = {
            number.token.casefold()
            for number in stated_numbers
            if number.dimension == "identifier"
        }
        ordinary_labels = mentioned_labels - identifier_labels
        for number in stated_numbers:
            if number.dimension == "identifier":
                continue
            candidates = [
                strings
                for strings, numbers in row_values
                if any(_numeric_fact_matches(number, fact) for fact in numbers)
            ]
            ordinary_labels_coexist = any(
                ordinary_labels.issubset(strings) for strings in candidates
            )
            identifiers_each_have_a_row = all(
                any(label in strings for strings in candidates)
                for label in identifier_labels
            )
            if candidates and not (ordinary_labels_coexist and identifiers_each_have_a_row):
                return True
    return False


def _dictionary_rows(value: Any):
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                yield item
            yield from _dictionary_rows(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from _dictionary_rows(item)


def _row_strings(row: dict[str, Any]) -> set[str]:
    return {
        value.casefold()
        for value in _scalar_values(row)
        if isinstance(value, str) and value.strip()
    }


def _scalar_values(value: Any):
    if isinstance(value, dict):
        for item in value.values():
            yield from _scalar_values(item)
    elif isinstance(value, list):
        for item in value:
            yield from _scalar_values(item)
    elif isinstance(value, (str, int, float)) and not isinstance(value, bool):
        yield value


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
        "unsupported_relationship": "Claim combines labels and a value that do not occur together in one cited evidence row.",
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
