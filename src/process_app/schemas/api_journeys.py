from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from process_app.schemas.api_process_story import EvidenceRef


class JourneyCreateRequest(BaseModel):
    log_ids: list[str] = Field(min_length=1, max_length=10)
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
    activity_column: str | None = None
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
    activity_column: str | None = None
    included: bool = True


class JourneyRecipe(BaseModel):
    recipe_id: str
    name: str
    created_at: datetime
    anchor_source_index: int = 0
    sources: list[JourneyRecipeSource]
    relationships: list[JourneyRecipeRelationship]
    steps: list[JourneyRecipeStep]


class JourneyRecipeCompatibility(BaseModel):
    recipe: JourneyRecipe
    compatible: bool
    reasons: list[str] = Field(default_factory=list)


class FindingReviewTarget(BaseModel):
    value: str = Field(min_length=1, max_length=80)
    unit: str = Field(min_length=1, max_length=40)
    evidence_reference: str | None = Field(default=None, max_length=240)


class FindingReviewBaseline(BaseModel):
    source_log_ids: list[str] = Field(default_factory=list)
    start_at: str | None = None
    end_at: str | None = None
    case_count: int
    event_count: int
    metric_reference: str
    stage_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)


class FindingReviewRequest(BaseModel):
    status: Literal["new", "reviewing", "explained", "improvement_candidate"] = "new"
    note: str = Field(default="", max_length=2000)
    next_check: str = Field(min_length=1, max_length=500)
    review_after: date
    expected_direction: Literal["increase", "decrease", "maintain", "unknown"] = "unknown"
    user_confirmed_target: FindingReviewTarget | None = None
    verdict: Literal["plausible", "confirmed", "rejected", "corrected"] | None = None
    correction: str | None = Field(default=None, max_length=1000)
    priority_source_hint: Literal["ai", "deterministic_fallback"] = Field(
        default="deterministic_fallback",
        exclude=True,
    )


class FindingReviewRecord(FindingReviewRequest):
    finding_id: str
    finding_algorithm_version: str
    priority_source: Literal["ai", "deterministic_fallback", "not_priority"]
    baseline: FindingReviewBaseline
    created_at: datetime
    updated_at: datetime


class FindingRemeasureRequest(BaseModel):
    followup_log_id: str = Field(min_length=1)


class FindingMeasure(BaseModel):
    log_id: str
    start_at: str | None = None
    end_at: str | None = None
    value: float | None = None
    unit: Literal["seconds", "share"]
    population_count: int
    affected_count: int | None = None
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)


class FindingRemeasureResponse(BaseModel):
    status: Literal["comparable", "missing", "not_comparable"]
    finding_id: str
    metric_reference: str
    baseline: FindingMeasure
    followup: FindingMeasure | None = None
    absolute_change: float | None = None
    percentage_change: float | None = None
    direction: Literal["increased", "decreased", "unchanged", "unknown"] = "unknown"
    assessment: Literal["improved", "moved_away", "maintained", "not_assessed"] = "not_assessed"
    reason: str | None = None
    limitations: list[str] = Field(default_factory=list)

class JourneyRecord(BaseModel):
    journey_id: str
    log_ids: list[str]
    goal: str
    case_label: str
    anchor_log_id: str | None = None
    created_at: datetime
    status: Literal[
        "review_relationships",
        "relationship_confirmed",
        "steps_confirmed",
        "built",
    ]
    confirmed_relationship: RelationshipSuggestion | None = None
    confirmed_relationships: list[RelationshipSuggestion] = Field(default_factory=list)
    rejected_relationships: list[RelationshipSuggestion] = Field(default_factory=list)
    assisted_relationships: list[RelationshipSuggestion] = Field(default_factory=list)
    warnings_reviewed: bool = False
    confirmed_steps: list[JourneyStep] = Field(default_factory=list)
    example_journey: list[JourneyStepEvent] = Field(default_factory=list)
    generated_log_id: str | None = None
    first_finding: str | None = None
    recipe_version: int = 1
    applied_recipe_id: str | None = None
    undo_available: bool = False
    relationship_suggestion_cache: dict = Field(default_factory=dict)
    relationship_suggestion_source_fingerprints: dict[str, str] = Field(default_factory=dict)
    source_purposes: dict[str, Literal["process_steps", "descriptive_attributes", "excluded"]] = Field(default_factory=dict)
    attribute_mappings: list["JourneyAttributeMapping"] = Field(default_factory=list)
    built_source_fingerprints: dict[str, str] = Field(default_factory=dict)
    finding_reviews: dict[str, FindingReviewRecord] = Field(default_factory=dict)


class RelationshipSuggestionsResponse(BaseModel):
    journey_id: str
    files: list[JourneyFileSummary] = Field(default_factory=list)
    suggestions: list[RelationshipSuggestion]
    unsafe_suggestions: list[RelationshipSuggestion] = Field(default_factory=list)
    recommended_suggestion_ids: list[str] = Field(default_factory=list)
    recommended_anchor_log_id: str | None = None
    warnings: list[str] = Field(default_factory=list)


class ProcessDataGap(BaseModel):
    code: Literal["missing_identifier", "missing_dates", "missing_history"]
    message: str
    source_filenames: list[str] = Field(default_factory=list)


class ProcessCandidate(BaseModel):
    candidate_id: str
    title: str
    summary: str
    source_log_ids: list[str]
    source_filenames: list[str]
    relationships: list[RelationshipSuggestion] = Field(default_factory=list)
    stages: list[JourneyStep] = Field(default_factory=list)
    completeness_score: int = Field(ge=0, le=100)
    status: Literal["ready", "needs_data"]
    gaps: list[ProcessDataGap] = Field(default_factory=list)


class ProcessDraftResponse(BaseModel):
    journey_id: str
    title: str
    summary: str
    stages: list[JourneyStep] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    confirmation_required: bool = True
    clarification_question: str | None = None
    advanced_relationships: list[RelationshipSuggestion] = Field(default_factory=list)
    candidates: list[ProcessCandidate] = Field(default_factory=list)
    selected_candidate_id: str | None = None
    files: list[JourneyFileSummary] = Field(default_factory=list)
    source_purposes: dict[str, Literal["process_steps", "descriptive_attributes", "excluded"]] = Field(default_factory=dict)


class ProcessAssistanceRequest(BaseModel):
    desired_process: str | None = Field(default=None, max_length=300)
    language: Literal["English", "German"] = "English"


class AssistedProcessCandidate(BaseModel):
    candidate_id: str
    title: str
    summary: str
    evidence_score: int = Field(default=0, ge=0, le=100)
    source_filenames: list[str] = Field(default_factory=list)


class DesiredProcessAssessment(BaseModel):
    requested_process: str
    matched_candidate_id: str | None = None
    summary: str
    required_fields: list[str] = Field(default_factory=list)
    required_relationships: list[str] = Field(default_factory=list)


class ProcessAssistanceResponse(BaseModel):
    journey_id: str
    source: Literal["ai", "deterministic"]
    candidates: list[AssistedProcessCandidate] = Field(default_factory=list)
    desired_process: DesiredProcessAssessment | None = None
    validated_relationships: list[RelationshipSuggestion] = Field(default_factory=list)
    cache_hit: bool = False


class KnowledgeGraphNode(BaseModel):
    node_id: str
    label: str
    kind: Literal["process", "file", "missing_data"]
    status: Literal["ready", "needs_data", "validated"]
    evidence_score: int | None = Field(default=None, ge=0, le=100)


class KnowledgeGraphEdge(BaseModel):
    edge_id: str
    source: str
    target: str
    kind: Literal["supported_by", "validated_relationship", "missing"]
    label: str


class KnowledgeGraphResponse(BaseModel):
    journey_id: str
    nodes: list[KnowledgeGraphNode] = Field(default_factory=list)
    edges: list[KnowledgeGraphEdge] = Field(default_factory=list)
    selected_candidate_id: str | None = None


class RelationshipConfirmRequest(BaseModel):
    suggestion_id: str | None = None
    suggestion_ids: list[str] = Field(default_factory=list)
    rejected_suggestion_ids: list[str] = Field(default_factory=list)
    anchor_log_id: str | None = None


class JourneyBuildRequest(BaseModel):
    source_log_ids: list[str] = Field(default_factory=list)
    suggestion_ids: list[str] = Field(default_factory=list)
    steps: list[JourneyStep] = Field(default_factory=list)


class JourneySourcePurposeRequest(BaseModel):
    purpose: Literal["process_steps", "descriptive_attributes", "excluded"]


class JourneyAttributeMappingRequest(BaseModel):
    source_log_id: str
    source_identifier_column: str
    attribute_columns: list[str] = Field(min_length=1)
    output_labels: dict[str, str] = Field(default_factory=dict)
    source_log_ids: list[str] = Field(default_factory=list)
    relationship_suggestion_ids: list[str] = Field(default_factory=list)


class JourneyAttributeMapping(BaseModel):
    source_log_id: str
    source_structure_fingerprint: str = ""
    source_identifier_column: str
    attribute_columns: list[str]
    output_labels: dict[str, str]
    cardinality: Literal["one_to_one", "many_process_to_one_attribute"]
    matched_count: int
    unmatched_count: int
    coverage: float
    source_rows: dict[str, int] = Field(default_factory=dict)
