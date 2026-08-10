import re
from collections.abc import Iterable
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
    return number_tokens(candidate_text) - number_tokens(evidence_text)
