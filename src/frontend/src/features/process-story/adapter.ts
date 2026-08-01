import type { ProcessStory } from "./types";

export type ProcessStoryViewModel = {
  schemaVersion: "1.0";
  journeyId: string;
  generatedLogId: string;
  title: string;
  summary: string;
  lifecycleStatus: ProcessStory["lifecycle_status"];
  perspective: {
    caseLabel: string;
    caseIdSource: string;
    activitySource: string;
    timestampSource: string;
    confirmedByUser: boolean;
  };
  scope: {
    sourceLogIds: string[];
    caseCount: number;
    eventCount: number;
    startAt: string | null;
    endAt: string | null;
  };
  confidence: ProcessStory["confidence"];
  stages: Array<{
    stageId: string;
    label: string;
    activityNames: string[];
    position: number;
    caseCount: number;
    eventCount: number;
    medianDurationSeconds: number | null;
    isStart: boolean;
    isEnd: boolean;
    groupingSource: ProcessStory["stages"][number]["grouping_source"];
  }>;
  transitions: Array<{
    transitionId: string;
    sourceStageId: string;
    targetStageId: string;
    caseCount: number;
    eventCount: number;
    medianWaitingSeconds: number | null;
  }>;
  primaryPathStageIds: string[];
  branchStageIds: string[];
  findings: Array<{
    findingId: string;
    findingType: ProcessStory["findings"][number]["finding_type"];
    title: string;
    observedFact: string;
    interpretation: string | null;
    severity: ProcessStory["findings"][number]["severity"];
    rankScore: number;
    confidence: ProcessStory["confidence"];
    affectedCaseCount: number;
    affectedCaseIds: string[];
    stageIds: string[];
    evidenceRefs: ProcessStory["findings"][number]["evidence_refs"];
    limitations: string[];
  }>;
  priorityFindingId: string | null;
  suggestedQuestions: Array<{
    questionId: string;
    label: string;
    question: string;
    findingId: string | null;
    stageId: string | null;
  }>;
  limitations: ProcessStory["limitations"];
  generatedAt: string;
};

export function adaptProcessStory(story: ProcessStory): ProcessStoryViewModel {
  return {
    schemaVersion: story.schema_version,
    journeyId: story.journey_id,
    generatedLogId: story.generated_log_id,
    title: story.title,
    summary: story.summary,
    lifecycleStatus: story.lifecycle_status,
    perspective: {
      caseLabel: story.perspective.case_label,
      caseIdSource: story.perspective.case_id_source,
      activitySource: story.perspective.activity_source,
      timestampSource: story.perspective.timestamp_source,
      confirmedByUser: story.perspective.confirmed_by_user,
    },
    scope: {
      sourceLogIds: story.scope.source_log_ids,
      caseCount: story.scope.case_count,
      eventCount: story.scope.event_count,
      startAt: story.scope.start_at,
      endAt: story.scope.end_at,
    },
    confidence: story.confidence,
    stages: story.stages.map((stage) => ({
      stageId: stage.stage_id,
      label: stage.label,
      activityNames: stage.activity_names,
      position: stage.position,
      caseCount: stage.case_count,
      eventCount: stage.event_count,
      medianDurationSeconds: stage.median_duration_seconds,
      isStart: stage.is_start,
      isEnd: stage.is_end,
      groupingSource: stage.grouping_source,
    })),
    transitions: story.transitions.map((transition) => ({
      transitionId: transition.transition_id,
      sourceStageId: transition.source_stage_id,
      targetStageId: transition.target_stage_id,
      caseCount: transition.case_count,
      eventCount: transition.event_count,
      medianWaitingSeconds: transition.median_waiting_seconds,
    })),
    primaryPathStageIds: story.primary_path_stage_ids ?? [],
    branchStageIds: story.branch_stage_ids ?? story.stages.map((stage) => stage.stage_id),
    findings: story.findings.map((finding) => ({
      findingId: finding.finding_id,
      findingType: finding.finding_type,
      title: finding.title,
      observedFact: finding.observed_fact,
      interpretation: finding.interpretation,
      severity: finding.severity,
      rankScore: finding.rank_score,
      confidence: finding.confidence,
      affectedCaseCount: finding.affected_case_count,
      affectedCaseIds: finding.affected_case_ids,
      stageIds: finding.stage_ids,
      evidenceRefs: finding.evidence_refs,
      limitations: finding.limitations,
    })),
    priorityFindingId: story.priority_finding_id,
    suggestedQuestions: story.suggested_questions.map((question) => ({
      questionId: question.question_id,
      label: question.label,
      question: question.question,
      findingId: question.finding_id,
      stageId: question.stage_id,
    })),
    limitations: story.limitations,
    generatedAt: story.generated_at,
  };
}
