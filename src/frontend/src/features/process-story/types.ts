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
  finding_type: "long_wait" | "rework";
  title: string;
  observed_fact: string;
  interpretation: string | null;
  severity: "notice" | "important" | "urgent";
  rank_score: number;
  confidence: ConfidenceAssessment;
  affected_case_count: number;
  affected_case_ids: string[];
  stage_ids: string[];
  evidence_refs: EvidenceRef[];
  limitations: string[];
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

export type ProcessStory = {
  schema_version: "1.0";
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
  suggested_questions: SuggestedQuestion[];
  limitations: Limitation[];
  provenance: StoryProvenance;
  generated_at: string;
};
