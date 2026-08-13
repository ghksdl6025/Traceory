export type ScreenId = "import" | "logs" | "map" | "statistics" | "cases" | "agent" | "artifacts" | "settings";
export type AgentPhase = "idle" | "queued" | "running" | "cancelling" | "cancelled" | "completed" | "failed";

export type StoryDestinationContext = {
  status: "loading" | "valid" | "invalid";
  backHref: string;
  clearHref: string;
  findingId?: string;
  findingType?: "long_wait" | "rework" | "negative_outcome" | "unresolved";
  findingTitle?: string;
  affectedCount?: number;
  populationCount?: number;
  affectedCaseIds?: string[];
  stageLabels?: string[];
  stageLabel?: string;
  caseId?: string;
  sourceLabel?: string;
  prioritySource?: "ai" | "deterministic_fallback";
  algorithmVersion?: string;
  metricDefinition?: string;
  thresholdSource?: string;
  exclusions?: string[];
  analysis?: {
    typicalMedianWaitingSeconds: number | null;
    flaggedMedianWaitingSeconds: number | null;
    reviewThresholdSeconds: number;
    sampleCount: number;
    p90WaitingSeconds: number | null;
    excludedCount: number;
    trend: Array<{ period: string; sample_count: number; median_waiting_seconds: number; flagged_count: number }>;
    typicalTopRoute: string[];
    flaggedTopRoute: string[];
    segmentUnavailableReason: string | null;
  };
  scope?: { startAt: string | null; endAt: string | null };
  evidenceRefs?: Array<{
    label: string;
    case_id: string | null;
    source_log_id: string | null;
    source_filename: string | null;
    source_row_number: number | null;
  }>;
};
