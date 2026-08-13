"""Validate evidence-constrained AI priority and inference output."""

import json
import re

from pi_schemas.evidence import evidence_ids, unknown_evidence_ids, unsupported_number_tokens
from process_app.schemas.api_journeys import FindingReviewRecord
from process_app.schemas.api_process_story import ProcessStory, StoryInference, StoryPriority
from process_app.services.process_story_ai_contracts import (
    AILeadSelection,
    AISolutionVerification,
    clean_ai_json,
    output_uses_requested_language,
    sanitize_hypothesis,
    solution_uses_direct_language,
)
from process_app.services.process_story_ai_prompts import priority_prompt


AI_PRIORITY_PROMPT_VERSION = "story-priority-v23"


def with_verified_solutions(inference: StoryInference, output_text: str) -> StoryInference:
    verification = AISolutionVerification.model_validate(json.loads(clean_ai_json(output_text)))
    indexes = set(verification.supported_solution_indexes)
    return inference.model_copy(update={
        "solution_options": [
            solution
            for index, solution in enumerate(inference.solution_options)
            if index in indexes
        ]
    })


def inference_feedback(
    reviews: dict[str, FindingReviewRecord],
) -> list[dict[str, str | None]]:
    return [
        {
            "finding_id": finding_id,
            "verdict": review.verdict,
            "correction": review.correction,
        }
        for finding_id, review in reviews.items()
        if review.verdict is not None
    ]


def validated_ai_priority(
    story: ProcessStory,
    output_text: str,
    model: str,
    language: str = "English",
) -> tuple[StoryPriority, StoryInference | None]:
    selection = AILeadSelection.model_validate(json.loads(clean_ai_json(output_text)))
    language_values = [selection.why_this_was_prioritized]
    if selection.inference:
        language_values.extend((selection.inference.hypothesis, selection.inference.next_check))
        language_values.extend(
            text
            for solution in selection.inference.solution_options
            for text in (solution.title, solution.reversible_first_step)
        )
    if not output_uses_requested_language(language_values, language):
        raise ValueError("AI output did not use the requested response language.")
    candidates = {finding.finding_id: finding for finding in story.findings}
    selected = candidates.get(selection.selected_finding_id)
    if selected is None:
        raise ValueError("AI selected a finding outside the candidate set.")
    alternatives = [
        identifier
        for identifier in dict.fromkeys(selection.alternative_finding_ids)
        if identifier in candidates and identifier != selection.selected_finding_id
    ]
    if len(candidates) > 1 and not alternatives:
        alternatives = [
            identifier for identifier in candidates if identifier != selection.selected_finding_id
        ][:1]
    selected_evidence = evidence_ids(selected.evidence_refs)
    if unknown_evidence_ids(selection.cited_evidence_refs, selected_evidence):
        raise ValueError("AI cited evidence outside the selected finding.")
    reason = selection.why_this_was_prioritized.strip()
    if len([part for part in re.split(r"[.!?]+", reason) if part.strip()]) > 2:
        raise ValueError("AI priority explanation exceeds two sentences.")
    evidence_text = priority_prompt(story, "English")
    inference_text = json.dumps(
        selection.inference.model_dump(mode="json") if selection.inference else {},
        ensure_ascii=False,
    )
    if unsupported_number_tokens(f"{reason} {inference_text}", evidence_text):
        raise ValueError("AI priority explanation introduced an unsupported number.")
    if re.search(r"\b(finding|candidate|rank.?score|journey|mapping)\b", reason, re.I):
        raise ValueError("AI priority explanation exposed internal terminology.")
    inference = None
    if selection.inference:
        known_evidence = evidence_ids(
            reference
            for finding in story.findings
            for reference in finding.evidence_refs
        )
        cited_inference = {
            *selection.inference.supporting_evidence_refs,
            *selection.inference.counterevidence_refs,
            *(reference for alternative in selection.inference.alternatives for reference in alternative.supporting_evidence_refs),
            *(reference for solution in selection.inference.solution_options for reference in solution.supporting_evidence_refs),
        }
        if unknown_evidence_ids(cited_inference, known_evidence):
            raise ValueError("AI inference cited evidence outside the supplied Story.")
        inference_payload = selection.inference.model_dump(mode="json")
        inference_payload["hypothesis"] = sanitize_hypothesis(inference_payload["hypothesis"], language)
        inference_payload["confidence"] = (
            "low"
            if selected.confidence.level == "low" or selection.inference.confidence == "low"
            else "medium"
        )
        inference_payload["solution_options"] = [
            solution.model_dump(mode="json")
            for solution in selection.inference.solution_options
            if not unknown_evidence_ids(solution.supporting_evidence_refs, selected_evidence)
            and solution_uses_direct_language(solution, language)
            and not re.search(
                r"\b(bottleneck|handoff|process[ -]?mining)\b",
                json.dumps(solution.model_dump(mode="json"), ensure_ascii=False),
                re.I,
            )
        ]
        inference = StoryInference.model_validate({
            **inference_payload,
            "model": model,
            "prompt_version": AI_PRIORITY_PROMPT_VERSION,
        })
    priority = StoryPriority(
        source="ai",
        status="ready",
        finding_id=selected.finding_id,
        reason=reason,
        alternative_finding_ids=alternatives,
        cited_evidence_refs=list(dict.fromkeys(selection.cited_evidence_refs)),
        candidate_set_fingerprint=story.priority.candidate_set_fingerprint,
        ai_model=model,
        ai_prompt_version=AI_PRIORITY_PROMPT_VERSION,
    )
    return priority, inference
