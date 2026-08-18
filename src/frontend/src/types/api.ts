export type LogUploadResponse = {
  log_id: string;
  original_filename: string;
  stored_path: string;
  file_size_bytes: number;
  created_at: string;
  detected_format: string;
  csv_delimiter?: string | null;
  text_encoding?: string | null;
  header_detected?: boolean | null;
  confirmed_header_mode?: "first_row_is_names" | "all_rows_are_data" | null;
  source_row_offset?: number;
  structure_fingerprint?: string | null;
  structure_confirmed_at?: string | null;
  columns: string[];
  row_count: number | null;
  detected_case_column: string | null;
  detected_activity_column: string | null;
  detected_timestamp_column: string | null;
  detected_resource_column?: string | null;
  content_hash?: string | null;
  version?: number;
  source_log_id?: string | null;
  transformation_type?: "milestone_to_event_log" | "journey_event_log" | null;
  milestone_mapping?: MilestonePreviewRequest | null;
  transformation_warnings?: LogValidationIssue[];
  attribute_provenance?: Array<Record<string, unknown>>;
  column_mapping?: LogColumnMapping | null;
  process_context?: {
    summary: string;
    process_name?: string;
    case_label?: string;
    suggested_kpis?: string[];
    suggested_kpi_definitions?: SuggestedKpiDefinition[];
    suggested_case_filters?: SuggestedCaseFilter[];
  } | null;
};

export type SuggestedKpiDefinition = {
  label: string;
  calculation: "case_share" | "average_case_duration" | "average_time_between";
  include_activities: string[];
  match: "any" | "all";
  from_activity?: string | null;
  to_activity?: string | null;
  description?: string;
};

export type LogValidationIssue = {
  severity: "info" | "warning" | "error";
  code: string;
  message: string;
  column?: string | null;
  observed?: string;
  impact?: string;
  recovery_action?: string;
  source_row_numbers?: number[];
};

export type LogColumnMapping = {
    case_id_column: string | null;
    activity_column: string | null;
    timestamp_column: string | null;
    resource_column: string | null;
};

export type LogInputDiagnosis = {
  input_type: "event_log" | "milestone_table" | "snapshot_table" | "unknown";
  readiness: "ready" | "needs_confirmation" | "needs_conversion" | "limited" | "not_ready";
  can_reconstruct_history: boolean;
  message: string;
  candidate_case_id_column: string | null;
  candidate_milestone_columns: string[];
};

export type MilestoneEventPreview = {
  case_id: string;
  activity: string;
  timestamp: string;
  source_row_number: number;
  source_column: string;
  attributes: Record<string, unknown>;
};

export type MilestonePreviewRequest = {
  case_id_column?: string | null;
  milestone_columns?: string[];
  activity_names?: Record<string, string>;
};

export type MilestonePreviewResponse = {
  log_id: string;
  case_id_column: string;
  milestone_columns: string[];
  activity_names: Record<string, string>;
  preserved_attribute_columns: string[];
  case_count: number;
  event_count: number;
  preview_events: MilestoneEventPreview[];
  warnings: LogValidationIssue[];
};

export type LogProfileResponse = {
  log_id: string;
  detected_format: string;
  row_count: number;
  column_count: number;
  columns: string[];
  detected_mapping: LogColumnMapping;
  input_diagnosis: LogInputDiagnosis;
  validation_issues: LogValidationIssue[];
  case_count: number | null;
  event_count: number;
  activity_count: number | null;
  activities: string[];
  time_range: { start?: string | null; end?: string | null };
  top_activities: Array<{ name: string; count: number }>;
  top_start_activities: Array<{ name: string; count: number }>;
  top_end_activities: Array<{ name: string; count: number }>;
  top_variants: Array<{ variant: string; count: number }>;
  average_case_duration_seconds: number | null;
  median_case_duration_seconds: number | null;
  simple_bottleneck_candidates: Array<{
    transition: string;
    average_waiting_seconds: number;
  }>;
  domain_kpis: DomainKpi[];
  source_profile: SourceProfile;
};

export type SourceFieldProfile = {
  name: string;
  data_type: "empty" | "boolean" | "number" | "datetime" | "text";
  roles: Array<"identifier" | "date" | "status" | "amount" | "description" | "sensitive">;
  non_null_count: number;
  null_rate: number;
  unique_count: number;
  unique_ratio: number;
  examples: string[];
  date_range: { start?: string | null; end?: string | null };
};

export type SourceProfile = {
  fields: SourceFieldProfile[];
  flags: Array<"empty" | "reference_only" | "sensitive">;
};

export type DomainKpi = {
  label: string;
  value: string;
  reference: string;
  source: string;
};

export type LogPreviewResponse = {
  log_id: string;
  columns: string[];
  rows: Array<Record<string, unknown>>;
  row_count: number;
  preview_limit: number;
};

export type CaseSummary = {
  case_id: string;
  event_count: number;
  start_timestamp: string | null;
  end_timestamp: string | null;
  duration_seconds: number | null;
  variant: string;
};

export type CaseFilterContext = {
  preset?: string | null;
  start_time?: string | null;
  end_time?: string | null;
  variant?: string | null;
  variants?: string[];
  min_duration_seconds?: number | null;
  max_duration_seconds?: number | null;
  activity?: string | null;
  attribute_column?: string | null;
  attribute_value?: string | null;
};

export type CaseFilterValueOption = {
  value: string;
  case_count: number;
};

export type CaseFilterMetadataResponse = {
  log_id: string;
  time_start: string | null;
  time_end: string | null;
  duration_min_seconds: number | null;
  duration_max_seconds: number | null;
  duration_p50_seconds: number | null;
  duration_p80_seconds: number | null;
  duration_p95_seconds: number | null;
  activities: CaseFilterValueOption[];
  variants: CaseFilterValueOption[];
  attribute_columns: string[];
  selected_attribute: string | null;
  attribute_values: CaseFilterValueOption[];
};

export type CaseEvent = {
  activity: string;
  timestamp: string | null;
  attributes: Record<string, unknown>;
};

export type CaseListResponse = {
  log_id: string;
  total_cases: number;
  filtered_cases: number;
  limit: number;
  offset: number;
  selected_filter_key?: string | null;
  filter_context: CaseFilterContext;
  mapping: LogColumnMapping;
  available_filters: CaseFilterOption[];
  cases: CaseSummary[];
};

export type CaseFilterOption = {
  key: string;
  label: string;
  group: string;
  description: string;
  case_count: number;
  source: string;
  reference?: string | null;
};

export type SuggestedCaseFilter = {
  label: string;
  group: string;
  description: string;
  include_terms: string[];
  match?: "any" | "all";
};

export type CaseDetailResponse = CaseSummary & {
  log_id: string;
  events: CaseEvent[];
};

export type SourceRowResponse = {
  log_id: string;
  filename: string;
  source_row_number: number;
  values: Record<string, unknown>;
};

export type VariantSummary = {
  variant_id: string;
  activity_sequence: string[];
  case_count: number;
  percentage: number;
  average_duration_seconds: number | null;
};

export type VariantListResponse = {
  log_id: string;
  total_variants: number;
  total_cases: number;
  limit: number;
  offset: number;
  variants: VariantSummary[];
};

export type VariantComparisonSide = {
  variant: string;
  activity_sequence: string[];
  case_count: number;
  percentage: number;
  average_duration_seconds: number | null;
  median_duration_seconds: number | null;
};

export type VariantComparisonResponse = {
  log_id: string;
  left: VariantComparisonSide;
  right: VariantComparisonSide;
  common_activities: string[];
  left_only_activities: string[];
  right_only_activities: string[];
  common_transitions: string[];
  left_only_transitions: string[];
  right_only_transitions: string[];
  average_duration_difference_seconds: number | null;
};

export type ProcessMapNode = {
  id: string;
  label: string;
  count: number;
  case_count: number;
  is_start: boolean;
  is_end: boolean;
};

export type ProcessMapEdge = {
  source: string;
  target: string;
  count: number;
  case_count: number;
  avg_waiting_seconds: number | null;
  median_waiting_seconds: number | null;
};

export type ProcessMapMetric = "frequency" | "performance";

export type ProcessMapResponse = {
  log_id: string;
  metric: ProcessMapMetric;
  selected_filter_key?: string | null;
  filter_context: CaseFilterContext;
  discovery_algorithm: string;
  mapping: LogColumnMapping;
  nodes: ProcessMapNode[];
  edges: ProcessMapEdge[];
  summary: {
    case_count: number;
    event_count: number;
    activity_count: number;
    edge_count: number;
    start_activity_count: number;
    end_activity_count: number;
  };
  warnings: string[];
};

export type ProcessReplayNodeState = {
  activity: string;
  event_count: number;
};

export type ProcessReplayEdgeState = {
  source: string;
  target: string;
  moving_count: number;
  waiting_count: number;
};

export type ProcessReplayFrame = {
  timestamp: string;
  started_case_count: number;
  active_case_count: number;
  completed_case_count: number;
  completed_case_total: number;
  event_count: number;
  moving_count: number;
  waiting_count: number;
  nodes: ProcessReplayNodeState[];
  edges: ProcessReplayEdgeState[];
};

export type ProcessReplayResponse = {
  log_id: string;
  filter_context: CaseFilterContext;
  scope_case_count: number;
  replayable_case_count: number;
  event_count: number;
  timestamped_event_count: number;
  unplaced_event_count: number;
  start_timestamp: string | null;
  end_timestamp: string | null;
  bucket_seconds: number | null;
  frames: ProcessReplayFrame[];
  warnings: string[];
};

export type RunArtifactKind =
  | "trace_jsonl"
  | "trace_csv"
  | "summary_csv"
  | "visualization_png"
  | "result_json"
  | "other";

export type RunArtifact = {
  artifact_id: string;
  run_id: string;
  kind: RunArtifactKind;
  filename: string;
  relative_path: string;
  content_type: string;
  size_bytes: number;
  created_at: string;
  description?: string | null;
};

export type RunResultResponse = {
  run_id: string;
  log_id: string;
  question: string;
  options: Record<string, unknown>;
  lifecycle_status: "queued" | "running" | "cancelling" | "cancelled" | "completed" | "failed";
  runtime_status: string | null;
  inference_status?: "generated" | "deterministic_fallback" | "insufficient_evidence" | null;
  failure_code?: "agent_output_validation_failed" | "provider_failed" | "runtime_failed" | null;
  user_message?: string | null;
  answer: string | null;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
  duration_ms?: number | null;
  requires_approval: boolean;
  has_tool_proposal: boolean;
  approval_id?: string | null;
  tool_proposal_id?: string | null;
  artifacts: RunArtifact[];
  error?: { error_type?: string | null; message: string } | null;
};

export type RuntimeQueryResponse = RunResultResponse & {
  status: string;
  polling_url?: string | null;
  run_url?: string | null;
  conversation_id?: string | null;
};

export type RunArtifactsStatus = "available" | "empty";

export type RunArtifactsResponse = {
  run_id: string;
  status: RunArtifactsStatus;
  artifacts: RunArtifact[];
};

export type RunEvent = {
  activity: string;
  status: "started" | "completed" | "skipped" | "failed" | "pending";
  [key: string]: unknown;
};

export type RunEventsResponse = {
  run_id: string;
  status: string;
  events: RunEvent[];
};

export type ApprovalStatus = "pending" | "approved" | "rejected";
export type ApprovalDecision = "approve" | "reject" | "skip";
export type ApprovalActionType =
  | "create_follow_up_task"
  | "notify_order_manager"
  | "notify_warehouse_team"
  | "trigger_rpa_bot"
  | "open_manual_review"
  | "no_action";
export type ApprovalExecutionMode = "proposal_only" | "simulation_only" | "requires_human_approval";
export type ApprovalRiskLevel = "low" | "medium" | "high";

export type ApprovalActionProposal = {
  action_type: ApprovalActionType;
  action_description: string;
  target_object?: string | null;
  required_inputs: string[];
  execution_mode: ApprovalExecutionMode;
  reason?: string | null;
};

export type ApprovalRiskAssessment = {
  personal_data_involved: boolean;
  customer_or_order_data_exposed: boolean;
  permission_required: boolean;
  human_approval_required: boolean;
  audit_log_required: boolean;
  risk_level: ApprovalRiskLevel;
  risk_flags: string[];
  reason: string;
};

export type ApprovalRecord = {
  approval_id: string;
  trace_id: string;
  user_input: string;
  action: ApprovalActionProposal;
  risk_assessment: ApprovalRiskAssessment;
  status: ApprovalStatus;
  created_at: string;
  decided_at?: string | null;
  decision_reason?: string | null;
};

export type ActionExecutionStatus = "simulated_completed" | "blocked_no_approval" | "rejected" | "failed";
export type ActionExecutionResult = {
  execution_id: string;
  approval_id: string;
  trace_id: string;
  action_type: string;
  target_object?: string | null;
  status: ActionExecutionStatus;
  message: string;
  executed_at: string;
  real_execution_performed: boolean;
  simulation_only: boolean;
  business_action_executed: boolean;
};

export type ApprovalResponse = {
  approval_id: string;
  status: ApprovalStatus;
  decision?: ApprovalDecision | null;
  simulation_only: boolean;
  business_action_executed: boolean;
  production_executed: boolean;
  action_execution_result?: ActionExecutionResult | null;
  approval?: ApprovalRecord | null;
  error?: string | null;
};

export type ToolProposalStatus =
  | "proposed"
  | "needs_revision"
  | "approved"
  | "rejected"
  | "registered";
export type ToolProposalDecision = "approve" | "reject" | "skip";
export type ProposalReviewDecision = "approve" | "reject" | "request_revision";
export type ToolEvidenceType = "event_log" | "process_documentation" | "external_web" | "agent_inference";
export type ToolApprovalRequirement = "none" | "human_required" | "simulation_only";
export type ToolSafetyLevel = "read_only" | "proposes_action" | "execution_like";
export type ToolProposalValidationStatus = "valid" | "invalid";

export type ProposedToolTestCase = {
  name: string;
  input: Record<string, unknown>;
  expected_output_description: string;
};

export type ProposalValidationIssue = {
  severity: "error" | "warning";
  field: string;
  message: string;
};

export type ProposalValidationReport = {
  is_valid: boolean;
  issues: ProposalValidationIssue[];
};

export type ProposedAnalysisToolSpec = {
  name: string;
  description: string;
  rationale: string;
  method_basis: string;
  source_references: string[];
  input_schema: Record<string, unknown>;
  output_schema: Record<string, unknown>;
  required_evidence: ToolEvidenceType[];
  approval_requirement: ToolApprovalRequirement;
  safety_level: ToolSafetyLevel;
  safety_constraints: string[];
  pseudo_code?: string | null;
  implementation_notes?: string | null;
  test_cases: ProposedToolTestCase[];
  proposed_by: string;
  status: ToolProposalStatus;
};

export type ToolProposalReview = {
  reviewer: string;
  decision: ProposalReviewDecision;
  comment: string;
  reviewed_at: string;
};

export type StoredToolProposal = {
  proposal_id: string;
  proposal: ProposedAnalysisToolSpec;
  validation_report?: ProposalValidationReport | null;
  reviews: ToolProposalReview[];
  created_at: string;
  updated_at: string;
};

export type ToolProposalResponse = {
  proposal_id: string;
  status: ToolProposalStatus;
  decision?: ToolProposalDecision | null;
  generated_tool_id?: string | null;
  validation_status?: ToolProposalValidationStatus | null;
  sandbox_status?: string | null;
  proposal?: StoredToolProposal | null;
  error?: string | null;
};
export interface RelationshipSuggestion {
  suggestion_id: string;
  left_log_id: string;
  right_log_id: string;
  left_filename: string;
  right_filename: string;
  left_column: string;
  right_column: string;
  left_row_count: number;
  right_row_count: number;
  matched_distinct_count: number;
  left_match_rate: number;
  right_match_rate: number;
  unmatched_left_distinct_count: number;
  unmatched_right_distinct_count: number;
  duplicate_left_rows: number;
  duplicate_right_rows: number;
  cardinality: "one_to_one" | "one_to_many" | "many_to_one" | "many_to_many";
  sample_matches: string[];
  unmatched_left_examples: string[];
  unmatched_right_examples: string[];
  rationale: string[];
}

export interface JourneyRecord {
  journey_id: string;
  log_ids: string[];
  goal: string;
  case_label: string;
  anchor_log_id?: string | null;
  created_at: string;
  status: "review_relationships" | "relationship_confirmed" | "steps_confirmed" | "built";
  confirmed_relationship: RelationshipSuggestion | null;
  confirmed_relationships: RelationshipSuggestion[];
  rejected_relationships: RelationshipSuggestion[];
  warnings_reviewed: boolean;
  confirmed_steps: JourneyStep[];
  example_journey: JourneyStepEvent[];
  generated_log_id: string | null;
  first_finding: string | null;
  recipe_version: number;
  applied_recipe_id: string | null;
  undo_available: boolean;
  finding_reviews: Record<string, FindingReviewRecord>;
}

export interface FindingReviewTarget {
  value: string;
  unit: string;
  evidence_reference?: string | null;
}

export interface FindingReviewRequest {
  status: "new" | "reviewing" | "explained" | "improvement_candidate";
  note: string;
  next_check: string;
  review_after: string;
  expected_direction: "increase" | "decrease" | "maintain" | "unknown";
  user_confirmed_target?: FindingReviewTarget | null;
  verdict?: "plausible" | "confirmed" | "rejected" | "corrected" | null;
  correction?: string | null;
  priority_source_hint?: "ai" | "deterministic_fallback";
}

export interface FindingReviewRecord extends FindingReviewRequest {
  finding_id: string;
  finding_algorithm_version: string;
  priority_source: "ai" | "deterministic_fallback" | "not_priority";
  baseline: {
    source_log_ids: string[];
    start_at: string | null;
    end_at: string | null;
    case_count: number;
    event_count: number;
    metric_reference: string;
    stage_ids: string[];
    evidence_ids: string[];
  };
  created_at: string;
  updated_at: string;
}

export interface FindingMeasure {
  log_id: string;
  start_at: string | null;
  end_at: string | null;
  value: number | null;
  unit: "seconds" | "share";
  population_count: number;
  affected_count: number | null;
  evidence_refs: Array<{
    evidence_id: string;
    source_type: string;
    label: string;
    source_log_id?: string | null;
    case_id?: string | null;
    source_filename?: string | null;
    source_row_number?: number | null;
  }>;
}

export interface FindingRemeasureResponse {
  status: "comparable" | "missing" | "not_comparable";
  finding_id: string;
  metric_reference: string;
  baseline: FindingMeasure;
  followup: FindingMeasure | null;
  absolute_change: number | null;
  percentage_change: number | null;
  direction: "increased" | "decreased" | "unchanged" | "unknown";
  assessment: "improved" | "moved_away" | "maintained" | "not_assessed";
  reason: string | null;
  limitations: string[];
}

export interface JourneyRecipe {
  recipe_id: string;
  name: string;
  created_at: string;
  anchor_source_index?: number;
  sources: Array<{
    source_index: number;
    filename: string;
    required_columns: string[];
  }>;
  relationships: Array<{
    left_source_index: number;
    right_source_index: number;
    left_column: string;
    right_column: string;
  }>;
  steps: Array<{
    source_index: number;
    timestamp_column: string;
    activity_name: string;
    included: boolean;
  }>;
}

export interface JourneyRecipeCompatibility {
  recipe: JourneyRecipe;
  compatible: boolean;
  reasons: string[];
}

export interface JourneyFileSummary {
  log_id: string;
  filename: string;
  row_count: number;
  column_count: number;
  columns: string[];
  likely_role: string;
  date_columns: string[];
}

export interface RelationshipSuggestionsResponse {
  journey_id: string;
  files: JourneyFileSummary[];
  suggestions: RelationshipSuggestion[];
  unsafe_suggestions: RelationshipSuggestion[];
  recommended_suggestion_ids: string[];
  recommended_anchor_log_id?: string | null;
  warnings: string[];
}

export interface ProcessDraftResponse {
  journey_id: string;
  title: string;
  summary: string;
  stages: JourneyStep[];
  warnings: string[];
  confirmation_required: boolean;
  clarification_question: string | null;
  advanced_relationships: RelationshipSuggestion[];
  candidates: ProcessCandidate[];
  selected_candidate_id: string | null;
  files?: JourneyFileSummary[];
  source_purposes?: Record<string, "process_steps" | "descriptive_attributes" | "excluded">;
}

export interface ProcessDataGap {
  code: "missing_identifier" | "missing_dates" | "missing_history";
  message: string;
  source_filenames: string[];
}

export interface ProcessCandidate {
  candidate_id: string;
  title: string;
  summary: string;
  source_log_ids: string[];
  source_filenames: string[];
  relationships: RelationshipSuggestion[];
  stages: JourneyStep[];
  completeness_score: number;
  status: "ready" | "needs_data";
  gaps: ProcessDataGap[];
}

export interface AssistedProcessCandidate {
  candidate_id: string;
  title: string;
  summary: string;
  evidence_score: number;
  source_filenames: string[];
}

export interface DesiredProcessAssessment {
  requested_process: string;
  matched_candidate_id: string | null;
  summary: string;
  required_fields: string[];
  required_relationships: string[];
}

export interface ProcessAssistanceResponse {
  journey_id: string;
  source: "ai" | "deterministic";
  candidates: AssistedProcessCandidate[];
  desired_process: DesiredProcessAssessment | null;
  validated_relationships?: RelationshipSuggestion[];
  cache_hit: boolean;
}

export interface KnowledgeGraphNode {
  node_id: string;
  label: string;
  kind: "process" | "file" | "missing_data";
  status: "ready" | "needs_data" | "validated";
  evidence_score: number | null;
}

export interface KnowledgeGraphEdge {
  edge_id: string;
  source: string;
  target: string;
  kind: "supported_by" | "validated_relationship" | "missing";
  label: string;
}

export interface KnowledgeGraphResponse {
  journey_id: string;
  nodes: KnowledgeGraphNode[];
  edges: KnowledgeGraphEdge[];
  selected_candidate_id: string | null;
}

export interface JourneyStep {
  step_id: string;
  source_log_id: string;
  source_filename: string;
  timestamp_column: string;
  activity_name: string;
  activity_column?: string | null;
  included: boolean;
}

export interface JourneyStepEvent {
  step_id: string;
  activity_name: string;
  timestamp: string;
  source_filename: string;
  source_row_number: number;
}

export interface JourneyStepPreviewResponse {
  journey_id: string;
  case_id: string | null;
  steps: JourneyStep[];
  events: JourneyStepEvent[];
  warnings: string[];
}
