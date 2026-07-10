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
};

export type LogValidationIssue = {
  severity: "info" | "warning" | "error";
  code: string;
  message: string;
  column?: string | null;
};

export type LogProfileResponse = {
  log_id: string;
  detected_format: string;
  row_count: number;
  column_count: number;
  columns: string[];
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
};

export type LogPreviewResponse = {
  log_id: string;
  columns: string[];
  rows: Array<Record<string, unknown>>;
  row_count: number;
  preview_limit: number;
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

export type ProcessMapResponse = {
  log_id: string;
  metric: "frequency" | "performance";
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
  error?: string | null;
};

export type ToolProposalResponse = {
  proposal_id: string;
  status: string;
  decision?: "approve" | "reject" | "skip" | null;
  generated_tool_id?: string | null;
  validation_status?: string | null;
  sandbox_status?: string | null;
  error?: string | null;
};
