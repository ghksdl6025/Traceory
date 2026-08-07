"""Stable API contract for a Journey-owned Process Story."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class ConfidenceAssessment(BaseModel):
    level: Literal["low", "medium", "high"]
    score: float
    reasons: list[str] = Field(default_factory=list)


class ProcessPerspective(BaseModel):
    case_label: str
    case_id_source: str
    activity_source: str
    timestamp_source: str
    confirmed_by_user: bool


class ProcessScope(BaseModel):
    source_log_ids: list[str] = Field(default_factory=list)
    case_count: int
    event_count: int
    start_at: str | None = None
    end_at: str | None = None


class ProcessStage(BaseModel):
    stage_id: str
    label: str
    activity_names: list[str] = Field(default_factory=list)
    position: int
    case_count: int
    event_count: int
    median_duration_seconds: float | None = None
    is_start: bool = False
    is_end: bool = False
    grouping_source: Literal["deterministic", "agent_proposed", "user_confirmed"]


class ProcessTransition(BaseModel):
    transition_id: str
    source_stage_id: str
    target_stage_id: str
    case_count: int
    event_count: int
    median_waiting_seconds: float | None = None


class EvidenceRef(BaseModel):
    evidence_id: str
    source_type: Literal[
        "event_log",
        "process_documentation",
        "external_web",
        "user_confirmation",
    ]
    label: str
    source_log_id: str | None = None
    case_id: str | None = None
    source_filename: str | None = None
    source_row_number: int | None = None
    event_index: int | None = None
    value: str | float | int | bool | None = None


class FindingComparison(BaseModel):
    typical_case_count: int
    typical_median_waiting_seconds: float | None = None
    flagged_case_count: int
    flagged_median_waiting_seconds: float | None = None
    review_threshold_seconds: float
    sample_count: int = 0
    p90_waiting_seconds: float | None = None
    excluded_count: int = 0
    trend: list[dict] = Field(default_factory=list)
    typical_top_route: list[str] = Field(default_factory=list)
    flagged_top_route: list[str] = Field(default_factory=list)
    segment_unavailable_reason: str | None = None


class SegmentConcentration(BaseModel):
    attribute: str
    value: str
    affected_case_count: int
    segment_case_count: int
    affected_rate: float
    baseline_rate: float
    lift: float
    known_case_count: int
    missing_case_count: int
    affected_case_ids: list[str] = Field(default_factory=list)
    evidence_id: str


class ProcessFinding(BaseModel):
    finding_id: str
    finding_type: Literal["long_wait", "rework", "negative_outcome", "unresolved"]
    title: str
    title_de: str | None = None
    observed_fact: str
    observed_fact_de: str | None = None
    interpretation: str | None = None
    severity: Literal["notice", "important", "urgent"]
    rank_score: float
    confidence: ConfidenceAssessment
    affected_case_count: int
    affected_case_ids: list[str] = Field(default_factory=list)
    stage_ids: list[str] = Field(default_factory=list)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    comparison: FindingComparison | None = None
    segment_concentration: SegmentConcentration | None = None


class SuggestedQuestion(BaseModel):
    question_id: str
    label: str
    question: str
    finding_id: str | None = None
    stage_id: str | None = None


class SuggestedAction(BaseModel):
    label: str
    reason: str
    requires_approval: bool
    simulation_only: bool = True


class Limitation(BaseModel):
    code: str
    message: str


class StoryProvenance(BaseModel):
    generated_log_content_hash: str
    confirmed_steps_fingerprint: str
    confirmed_relationships_fingerprint: str
    finding_algorithm_version: str
    stage_grouping_version: str


class StoryPriority(BaseModel):
    source: Literal["ai", "deterministic_fallback"] = "deterministic_fallback"
    status: Literal["unavailable", "ready", "failed", "invalid"] = "unavailable"
    finding_id: str | None = None
    reason: str | None = None
    alternative_finding_ids: list[str] = Field(default_factory=list)
    cited_evidence_refs: list[str] = Field(default_factory=list)
    candidate_set_fingerprint: str
    ai_model: str | None = None
    ai_prompt_version: str | None = None


class InferenceAlternative(BaseModel):
    hypothesis: str = Field(min_length=1, max_length=500)
    supporting_evidence_refs: list[str] = Field(min_length=1)


class StorySolutionOption(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    mechanism: str = Field(min_length=1, max_length=500)
    supporting_evidence_refs: list[str] = Field(min_length=1)
    effort: Literal["low", "medium", "high"]
    risk: Literal["low", "medium", "high"]
    tradeoff: str = Field(min_length=1, max_length=500)
    reversible_first_step: str = Field(min_length=1, max_length=500)
    success_measure: str = Field(min_length=1, max_length=500)
    assumptions: list[str] = Field(default_factory=list, max_length=3)


class StoryInference(BaseModel):
    hypothesis: str = Field(min_length=1, max_length=500)
    confidence: Literal["low", "medium", "high"]
    supporting_evidence_refs: list[str] = Field(min_length=1)
    counterevidence_refs: list[str] = Field(default_factory=list)
    alternatives: list[InferenceAlternative] = Field(default_factory=list, max_length=2)
    solution_options: list[StorySolutionOption] = Field(default_factory=list, max_length=3)
    next_check: str = Field(min_length=1, max_length=500)
    limitations: list[str] = Field(default_factory=list)
    model: str
    prompt_version: str


class StoryBusinessContext(BaseModel):
    business_entity: str = Field(min_length=1, max_length=80)
    completion_activities: list[str] = Field(default_factory=list)
    negative_outcome_activities: list[str] = Field(default_factory=list)
    confidence: Literal["low", "medium", "high"]
    reasoning: str = Field(min_length=1, max_length=500)
    source: Literal["ai"] = "ai"
    model: str
    prompt_version: str


class TerminalOutcomeValue(BaseModel):
    value: str
    count: int
    rate: float
    affected_item_ids: list[str] = Field(default_factory=list)
    source_evidence_refs: list[EvidenceRef] = Field(default_factory=list)


class TerminalOutcomeSummary(BaseModel):
    values: list[TerminalOutcomeValue] = Field(default_factory=list)
    inferred_completion_values: list[str] = Field(default_factory=list)
    completion_assumption: str | None = None
    assumption_confidence: Literal["low", "medium", "high"] | None = None
    assumption_requires_confirmation: bool = False


class ProcessStory(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    journey_id: str
    generated_log_id: str
    title: str
    summary: str
    lifecycle_status: Literal["building", "ready", "degraded", "failed"]
    perspective: ProcessPerspective
    scope: ProcessScope
    confidence: ConfidenceAssessment
    stages: list[ProcessStage] = Field(default_factory=list)
    transitions: list[ProcessTransition] = Field(default_factory=list)
    primary_path_stage_ids: list[str] = Field(default_factory=list)
    branch_stage_ids: list[str] = Field(default_factory=list)
    findings: list[ProcessFinding] = Field(default_factory=list)
    priority_finding_id: str | None = None
    priority: StoryPriority
    business_context: StoryBusinessContext | None = None
    terminal_outcome_summary: TerminalOutcomeSummary | None = None
    inference: StoryInference | None = None
    suggested_questions: list[SuggestedQuestion] = Field(default_factory=list)
    limitations: list[Limitation] = Field(default_factory=list)
    provenance: StoryProvenance
    generated_at: str

    @model_validator(mode="after")
    def validate_inference_evidence(self) -> "ProcessStory":
        if self.inference is None:
            return self
        available = {
            reference.evidence_id
            for finding in self.findings
            for reference in finding.evidence_refs
        }
        cited = {
            *self.inference.supporting_evidence_refs,
            *self.inference.counterevidence_refs,
            *(
                reference
                for alternative in self.inference.alternatives
                for reference in alternative.supporting_evidence_refs
            ),
            *(
                reference
                for solution in self.inference.solution_options
                for reference in solution.supporting_evidence_refs
            ),
        }
        if unknown := cited - available:
            raise ValueError(f"Inference cites unknown evidence: {', '.join(sorted(unknown))}")
        return self
