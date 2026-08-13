export type ConfidenceAssessment = {
  level: "low" | "medium" | "high";
  score: number;
  reasons: string[];
};

export type ProcessPerspective = {
  case_label: string;
  case_id_source: string;
  activity_source: string;
  timestamp_source: string;
  confirmed_by_user: boolean;
};

export type ProcessScope = {
  source_log_ids: string[];
  case_count: number;
  event_count: number;
  start_at: string | null;
  end_at: string | null;
};

export type ProcessStage = {
  stage_id: string;
  label: string;
  activity_names: string[];
  position: number;
  case_count: number;
  event_count: number;
  median_duration_seconds: number | null;
  is_start: boolean;
  is_end: boolean;
  grouping_source: "deterministic" | "agent_proposed" | "user_confirmed";
};

export type ProcessTransition = {
  transition_id: string;
  source_stage_id: string;
  target_stage_id: string;
  case_count: number;
  event_count: number;
  median_waiting_seconds: number | null;
};

export type EvidenceRef = {
  evidence_id: string;
  source_type: "event_log" | "process_documentation" | "external_web" | "user_confirmation";
  label: string;
  source_log_id: string | null;
  case_id: string | null;
  source_filename: string | null;
  source_row_number: number | null;
  event_index: number | null;
  value: string | number | boolean | null;
};

export type ProcessFinding = {
  finding_id: string;
  finding_type: "long_wait" | "rework" | "negative_outcome" | "unresolved";
  title: string;
  title_de: string | null;
  observed_fact: string;
  observed_fact_de: string | null;
  interpretation: string | null;
  severity: "notice" | "important" | "urgent";
  rank_score: number;
  confidence: ConfidenceAssessment;
  affected_case_count: number;
  affected_case_ids: string[];
  stage_ids: string[];
  evidence_refs: EvidenceRef[];
  limitations: string[];
  comparison?: {
    typical_case_count: number;
    typical_median_waiting_seconds: number | null;
    flagged_case_count: number;
    flagged_median_waiting_seconds: number | null;
    review_threshold_seconds: number;
    sample_count?: number;
    p90_waiting_seconds?: number | null;
    excluded_count?: number;
    trend?: Array<{ period: string; sample_count: number; median_waiting_seconds: number; flagged_count: number }>;
    typical_top_route?: string[];
    flagged_top_route?: string[];
    segment_unavailable_reason?: string | null;
  } | null;
  segment_concentration?: {
    attribute: string;
    value: string;
    affected_case_count: number;
    segment_case_count: number;
    affected_rate: number;
    baseline_rate: number;
    lift: number;
    known_case_count: number;
    missing_case_count: number;
    affected_case_ids: string[];
    evidence_id: string;
  } | null;
};

export type SuggestedQuestion = {
  question_id: string;
  label: string;
  question: string;
  finding_id: string | null;
  stage_id: string | null;
};

export type Limitation = {
  code: string;
  message: string;
};

export type StoryProvenance = {
  generated_log_content_hash: string;
  confirmed_steps_fingerprint: string;
  confirmed_relationships_fingerprint: string;
  finding_algorithm_version: string;
  stage_grouping_version: string;
};

export type StoryInference = {
  hypothesis: string;
  confidence: "low" | "medium" | "high";
  supporting_evidence_refs: string[];
  counterevidence_refs: string[];
  alternatives: Array<{
    hypothesis: string;
    supporting_evidence_refs: string[];
  }>;
  solution_options: Array<{
    title: string;
    mechanism: string;
    supporting_evidence_refs: string[];
    effort: "low" | "medium" | "high";
    risk: "low" | "medium" | "high";
    tradeoff: string;
    reversible_first_step: string;
    success_measure: string;
    assumptions: string[];
  }>;
  next_check: string;
  limitations: string[];
  model: string;
  prompt_version: string;
};

export type StoryBusinessContext = {
  business_entity: string;
  completion_activities: string[];
  negative_outcome_activities: string[];
  confidence: "low" | "medium" | "high";
  reasoning: string;
  source: "ai";
  model: string;
  prompt_version: string;
};

export type TerminalOutcomeSummary = {
  values: Array<{
    value: string;
    count: number;
    rate: number;
    affected_item_ids: string[];
    source_evidence_refs: EvidenceRef[];
  }>;
  inferred_completion_values: string[];
  completion_assumption: string | null;
  assumption_confidence: "low" | "medium" | "high" | null;
  assumption_requires_confirmation: boolean;
};

export type ProcessStory = {
  schema_version: "1.0";
  story_revision: string;
  story_projection: "base" | "ai_priority";
  journey_id: string;
  generated_log_id: string;
  title: string;
  summary: string;
  lifecycle_status: "building" | "ready" | "degraded" | "failed";
  perspective: ProcessPerspective;
  scope: ProcessScope;
  confidence: ConfidenceAssessment;
  stages: ProcessStage[];
  transitions: ProcessTransition[];
  primary_path_stage_ids: string[];
  branch_stage_ids: string[];
  findings: ProcessFinding[];
  priority_finding_id: string | null;
  priority: {
    source: "ai" | "deterministic_fallback";
    status: "unavailable" | "ready" | "failed" | "invalid";
    finding_id: string | null;
    reason: string | null;
    alternative_finding_ids: string[];
    cited_evidence_refs: string[];
    candidate_set_fingerprint: string;
    ai_model: string | null;
    ai_prompt_version: string | null;
  };
  business_context?: StoryBusinessContext | null;
  terminal_outcome_summary?: TerminalOutcomeSummary | null;
  inference?: StoryInference | null;
  suggested_questions: SuggestedQuestion[];
  limitations: Limitation[];
  provenance: StoryProvenance;
  generated_at: string;
};
