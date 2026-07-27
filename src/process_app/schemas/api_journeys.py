from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class JourneyCreateRequest(BaseModel):
    log_ids: list[str] = Field(min_length=2, max_length=10)
    goal: str = "Understand orders and deliveries"
    case_label: str = "Order"


class RelationshipSuggestion(BaseModel):
    suggestion_id: str
    left_log_id: str
    right_log_id: str
    left_filename: str
    right_filename: str
    left_column: str
    right_column: str
    left_row_count: int
    right_row_count: int
    matched_distinct_count: int
    left_match_rate: float
    right_match_rate: float
    unmatched_left_distinct_count: int
    unmatched_right_distinct_count: int
    duplicate_left_rows: int
    duplicate_right_rows: int
    cardinality: Literal["one_to_one", "one_to_many", "many_to_one", "many_to_many"]
    sample_matches: list[str]
    unmatched_left_examples: list[str]
    unmatched_right_examples: list[str]
    rationale: list[str]


class JourneyStep(BaseModel):
    step_id: str
    source_log_id: str
    source_filename: str
    timestamp_column: str
    activity_name: str
    included: bool = True


class JourneyStepEvent(BaseModel):
    step_id: str
    activity_name: str
    timestamp: str
    source_filename: str
    source_row_number: int


class JourneyStepPreviewRequest(BaseModel):
    steps: list[JourneyStep]


class JourneyStepPreviewResponse(BaseModel):
    journey_id: str
    case_id: str | None
    steps: list[JourneyStep]
    events: list[JourneyStepEvent]
    warnings: list[str] = Field(default_factory=list)


class JourneyFileSummary(BaseModel):
    log_id: str
    filename: str
    row_count: int
    column_count: int
    columns: list[str]
    likely_role: str
    date_columns: list[str] = Field(default_factory=list)


class JourneyRecipeSource(BaseModel):
    source_index: int
    filename: str
    required_columns: list[str]


class JourneyRecipeRelationship(BaseModel):
    left_source_index: int
    right_source_index: int
    left_column: str
    right_column: str


class JourneyRecipeStep(BaseModel):
    source_index: int
    timestamp_column: str
    activity_name: str
    included: bool = True


class JourneyRecipe(BaseModel):
    recipe_id: str
    name: str
    created_at: datetime
    sources: list[JourneyRecipeSource]
    relationships: list[JourneyRecipeRelationship]
    steps: list[JourneyRecipeStep]


class JourneyRecipeCompatibility(BaseModel):
    recipe: JourneyRecipe
    compatible: bool
    reasons: list[str] = Field(default_factory=list)


class JourneyRecord(BaseModel):
    journey_id: str
    log_ids: list[str]
    goal: str
    case_label: str
    created_at: datetime
    status: Literal[
        "review_relationships",
        "relationship_confirmed",
        "steps_confirmed",
        "built",
    ]
    confirmed_relationship: RelationshipSuggestion | None = None
    confirmed_relationships: list[RelationshipSuggestion] = Field(default_factory=list)
    warnings_reviewed: bool = False
    confirmed_steps: list[JourneyStep] = Field(default_factory=list)
    example_journey: list[JourneyStepEvent] = Field(default_factory=list)
    generated_log_id: str | None = None
    first_finding: str | None = None
    recipe_version: int = 1
    applied_recipe_id: str | None = None
    undo_available: bool = False


class RelationshipSuggestionsResponse(BaseModel):
    journey_id: str
    files: list[JourneyFileSummary] = Field(default_factory=list)
    suggestions: list[RelationshipSuggestion]
    recommended_suggestion_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ProcessDraftResponse(BaseModel):
    journey_id: str
    title: str
    summary: str
    stages: list[JourneyStep] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    confirmation_required: bool = True
    clarification_question: str | None = None
    advanced_relationships: list[RelationshipSuggestion] = Field(default_factory=list)


class RelationshipConfirmRequest(BaseModel):
    suggestion_id: str | None = None
    suggestion_ids: list[str] = Field(default_factory=list)
