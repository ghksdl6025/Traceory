export type ApiErrorDetail = {
  error_code?: string;
  message?: string;
  details?: Record<string, unknown>;
};

export type LogUploadResponse = {
  log_id: string;
  original_filename: string;
  stored_path: string;
  file_size_bytes: number;
  created_at: string;
  detected_format: string;
  columns: string[];
  row_count: number | null;
  detected_case_column: string | null;
  detected_activity_column: string | null;
  detected_timestamp_column: string | null;
  detected_resource_column?: string | null;
  content_hash?: string | null;
  version?: number;
  source_log_id?: string | null;
  transformation_type?: "milestone_to_event_log" | null;
  milestone_mapping?: MilestonePreviewRequest | null;
  transformation_warnings?: LogValidationIssue[];
  column_mapping?: LogColumnMapping | null;
  process_context?: {
    summary: string;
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

export type RunArtifact = {
  artifact_id: string;
  run_id: string;
  kind: string;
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
  lifecycle_status: "queued" | "running" | "completed" | "failed";
  runtime_status: string | null;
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

export type RunArtifactsResponse = {
  run_id: string;
  status: string;
  artifacts: RunArtifact[];
};

export type ApprovalResponse = {
  approval_id: string;
  status: string;
  decision?: "approve" | "reject" | "skip" | null;
  simulation_only: boolean;
  business_action_executed: boolean;
  production_executed: boolean;
  action_execution_result?: Record<string, unknown> | null;
  approval?: Record<string, unknown> | null;
  error?: string | null;
};

export type ToolProposalResponse = {
  proposal_id: string;
  status: string;
  decision?: "approve" | "reject" | "skip" | null;
  generated_tool_id?: string | null;
  validation_status?: string | null;
  sandbox_status?: string | null;
  proposal?: Record<string, unknown> | null;
  error?: string | null;
};
