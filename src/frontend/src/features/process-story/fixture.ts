import { adaptProcessStory } from "./adapter";
import type { ProcessStory } from "./types";

export const processStoryFixture = {
  schema_version: "1.0",
  journey_id: "journey-1",
  generated_log_id: "generated-log-1",
  title: "Order delivery story",
  summary: "Orders usually move from order to delivery.",
  lifecycle_status: "ready",
  perspective: {
    case_label: "Order",
    case_id_source: "orders.Order No",
    activity_source: "confirmed journey steps",
    timestamp_source: "confirmed journey steps",
    confirmed_by_user: true,
  },
  scope: {
    source_log_ids: ["orders", "shipments"],
    case_count: 2,
    event_count: 6,
    start_at: "2026-07-01T09:00:00Z",
    end_at: "2026-07-02T09:00:00Z",
  },
  confidence: {
    level: "high",
    score: 0.9,
    reasons: ["Confirmed mappings were used."],
  },
  stages: [
    {
      stage_id: "ordered",
      label: "Order received",
      activity_names: ["Ordered"],
      position: 1,
      case_count: 2,
      event_count: 2,
      median_duration_seconds: null,
      is_start: true,
      is_end: false,
      grouping_source: "deterministic",
    },
  ],
  transitions: [],
  findings: [
    {
      finding_id: "wait-1",
      finding_type: "long_wait",
      title: "Orders waited before delivery",
      observed_fact: "One order waited 12 hours.",
      interpretation: null,
      severity: "important",
      rank_score: 0.8,
      confidence: {
        level: "high",
        score: 0.9,
        reasons: ["Timestamps are available."],
      },
      affected_case_count: 1,
      affected_case_ids: ["O-1"],
      stage_ids: ["ordered"],
      evidence_refs: [
        {
          evidence_id: "event-1",
          source_type: "event_log",
          label: "Delivery timestamp for O-1",
          source_log_id: "shipments",
          case_id: "O-1",
          source_filename: "shipments.xlsx",
          source_row_number: 4,
          event_index: 2,
          value: 43200,
        },
      ],
      limitations: [],
    },
  ],
  priority_finding_id: "wait-1",
  suggested_questions: [],
  limitations: [],
  provenance: {
    generated_log_content_hash: "log-hash",
    confirmed_steps_fingerprint: "steps-hash",
    confirmed_relationships_fingerprint: "relationships-hash",
    finding_algorithm_version: "1.0",
    stage_grouping_version: "1.0",
  },
  generated_at: "2026-07-27T12:00:00Z",
} satisfies ProcessStory;

export const processStoryFixtureViewModel = adaptProcessStory(processStoryFixture);
