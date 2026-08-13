import re
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel


EvidenceSourceType = Literal[
    "event_log",
    "process_documentation",
    "external_web",
    "user_confirmation",
]
EvidenceValue = str | float | int | bool | None


class EvidenceRef(BaseModel):
    evidence_id: str
    source_type: EvidenceSourceType
    label: str
    source_log_id: str | None = None
    case_id: str | None = None
    source_filename: str | None = None
    source_row_number: int | None = None
    event_index: int | None = None
    value: EvidenceValue = None


def evidence_ids(references: Iterable[EvidenceRef]) -> set[str]:
    return {reference.evidence_id for reference in references}


def unknown_evidence_ids(
    cited_ids: Iterable[str],
    available_ids: Iterable[str],
) -> set[str]:
    return set(cited_ids) - set(available_ids)


def number_tokens(value: str) -> set[str]:
    return set(re.findall(r"(?<![\w-])\d+(?:[.,]\d+)?%?", value))


def unsupported_number_tokens(candidate_text: str, evidence_text: str) -> set[str]:
    supported = {
        normalized
        for token in number_tokens(evidence_text)
        if (normalized := _normalized_number_token(token)) is not None
    }
    return {
        token
        for token in number_tokens(candidate_text)
        if _normalized_number_token(token) not in supported
    }


def _normalized_number_token(token: str) -> tuple[Decimal, bool] | None:
    percent = token.endswith("%")
    value = token[:-1] if percent else token
    try:
        return Decimal(value.replace(",", ".")).normalize(), percent
    except InvalidOperation:
        return None
