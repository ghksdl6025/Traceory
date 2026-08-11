"""Structured AI response contracts and language guards for Process Story."""

import re
from typing import Literal

from pydantic import BaseModel, Field

from process_app.schemas.api_process_story import InferenceAlternative, StorySolutionOption


class AIInference(BaseModel):
    hypothesis: str = Field(min_length=1, max_length=500)
    confidence: Literal["low", "medium", "high"]
    supporting_evidence_refs: list[str] = Field(min_length=1)
    counterevidence_refs: list[str] = Field(default_factory=list)
    alternatives: list[InferenceAlternative] = Field(default_factory=list, max_length=2)
    solution_options: list[StorySolutionOption] = Field(default_factory=list, max_length=2)
    next_check: str = Field(min_length=1, max_length=500)
    limitations: list[str] = Field(default_factory=list)


class AISolutionVerification(BaseModel):
    supported_solution_indexes: list[int] = Field(default_factory=list)


class AIBusinessContext(BaseModel):
    business_entity: str = Field(min_length=1, max_length=80)
    completion_activities: list[str] = Field(default_factory=list)
    negative_outcome_activities: list[str] = Field(default_factory=list)
    confidence: Literal["low", "medium", "high"]
    reasoning: str = Field(min_length=1, max_length=500)


class AILeadSelection(BaseModel):
    selected_finding_id: str
    why_this_was_prioritized: str = Field(min_length=1, max_length=240)
    alternative_finding_ids: list[str] = Field(default_factory=list)
    cited_evidence_refs: list[str] = Field(min_length=1)
    inference: AIInference | None = None


def clean_ai_json(output_text: str) -> str:
    cleaned = output_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.removeprefix("```json").removeprefix("```")
        cleaned = cleaned.removesuffix("```").strip()
    return cleaned


def normalize_ai_language(output_text: str, language: str) -> str:
    if language != "German":
        return output_text
    output_text = re.sub(r"\b(?:Refounds|Refonds|Refunds|Refunde)\b", "Rückerstattungen", output_text, flags=re.I)
    return re.sub(r"\bBei Mobile Bestellungen\b", "Bei mobilen Bestellungen", output_text)


def localized_next_check(value: str, language: str) -> str:
    if language == "German" and re.search(r"\b(?:review|findings?|after|data collection)\b", value, re.I):
        return "Prüfen Sie die betroffenen Vorgänge nach dem ersten Test erneut."
    if language == "German" and value.strip().casefold() == "nach der ersten datenerhebung":
        return "Prüfen Sie die Ergebnisse nach der ersten Datenerhebung."
    return value


def sanitize_hypothesis(value: str, language: str) -> str:
    if language == "German":
        return re.sub(
            r"\s+(?:wegen|aufgrund|durch)\b.*?(?:[,;]?\s*die Ursache ist unklar\.?$)",
            "; die Ursache ist unklar.",
            value,
            flags=re.I,
        )
    return re.sub(
        r"\s+(?:due to|because of|caused by)\b.*?(?:[,;]?\s*(?:the )?cause is unknown\.?$)",
        "; the cause is unknown.",
        value,
        flags=re.I,
    )


def solution_uses_direct_language(solution: StorySolutionOption, language: str) -> bool:
    if language != "German":
        return True
    title = getattr(solution, "title", "").strip()
    first_step = solution.reversible_first_step.strip()
    return not re.match(r"^(?:Notiere|Prüfe|Teste|Überwache)\b", title, re.I) and not re.match(
        r"^(?:Durchführung|Prüfung|Analyse|Überwachung|Beginnen Sie mit .+ zu )\b",
        first_step,
        re.I,
    )
