"""Prompt and validate AI-inferred Process Story business context."""

import json

from process_app.schemas.api_process_story import ProcessStory, StoryBusinessContext
from process_app.services.process_story_ai_contracts import AIBusinessContext, clean_ai_json


BUSINESS_CONTEXT_PROMPT_VERSION = "business-context-v1"


def business_context_prompt(
    story: ProcessStory,
    end_counts: dict[str, int],
    language: str,
) -> str:
    return (
        "Infer a plain-language business entity and the semantic role of terminal activities. "
        "Choose completion_activities and negative_outcome_activities only from the exact supplied "
        "activity labels. Leave either list empty when the labels do not support the inference. "
        "Do not invent an SLA, outcome, activity, or business fact. Return JSON only with "
        "business_entity, completion_activities, negative_outcome_activities, confidence, and reasoning. "
        "Set confidence to exactly low, medium, or high. Keep reasoning under 240 characters. "
        f"Write business_entity and reasoning in {language}. Input: "
        f"{json.dumps({'title': story.title, 'case_label': story.perspective.case_label, 'activities': [stage.label for stage in story.stages], 'terminal_activity_counts': end_counts}, ensure_ascii=False, sort_keys=True)}"
    )


def validated_business_context(
    story: ProcessStory,
    output_text: str,
    model: str,
) -> StoryBusinessContext:
    context = AIBusinessContext.model_validate(json.loads(clean_ai_json(output_text)))
    activities = {stage.label for stage in story.stages}
    selected = {*context.completion_activities, *context.negative_outcome_activities}
    if selected - activities:
        raise ValueError("AI business context selected an activity outside the Story.")
    if set(context.completion_activities) & set(context.negative_outcome_activities):
        raise ValueError("An activity cannot be both completion and negative outcome.")
    return StoryBusinessContext(
        **context.model_dump(mode="json"),
        model=model,
        prompt_version=BUSINESS_CONTEXT_PROMPT_VERSION,
    )
