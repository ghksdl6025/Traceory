import type { ProcessStory } from "./types";

export type ProcessStoryViewModel = {
  schemaVersion: "1.0";
  storyRevision: string;
  storyProjection: "base" | "ai_priority";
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
    titleDe: string | null;
    observedFact: string;
    observedFactDe: string | null;
    interpretation: string | null;
    severity: ProcessStory["findings"][number]["severity"];
    rankScore: number;
    confidence: ProcessStory["confidence"];
    affectedCaseCount: number;
    affectedCaseIds: string[];
    stageIds: string[];
    evidenceRefs: ProcessStory["findings"][number]["evidence_refs"];
    limitations: string[];
    comparison: {
      typicalCaseCount: number;
      typicalMedianWaitingSeconds: number | null;
      flaggedCaseCount: number;
      flaggedMedianWaitingSeconds: number | null;
      reviewThresholdSeconds: number;
      sampleCount: number;
      p90WaitingSeconds: number | null;
      excludedCount: number;
      trend: Array<{ period: string; sample_count: number; median_waiting_seconds: number; flagged_count: number }>;
      typicalTopRoute: string[];
      flaggedTopRoute: string[];
      segmentUnavailableReason: string | null;
    } | null;
    segmentConcentration: {
      attribute: string;
      value: string;
      affectedCaseCount: number;
      segmentCaseCount: number;
      affectedRate: number;
      baselineRate: number;
      lift: number;
      knownCaseCount: number;
      missingCaseCount: number;
      affectedCaseIds: string[];
      evidenceId: string;
    } | null;
  }>;
  priorityFindingId: string | null;
  priority: {
    source: ProcessStory["priority"]["source"];
    status: ProcessStory["priority"]["status"];
    reason: string | null;
    alternativeFindingIds: string[];
  };
  businessContext: {
    businessEntity: string;
    completionActivities: string[];
    negativeOutcomeActivities: string[];
    confidence: "low" | "medium" | "high";
    reasoning: string;
  } | null;
  terminalOutcomeSummary: {
    values: Array<{
      value: string;
      count: number;
      rate: number;
      affectedItemIds: string[];
      sourceEvidenceRefs: ProcessStory["findings"][number]["evidence_refs"];
    }>;
    inferredCompletionValues: string[];
    completionAssumption: string | null;
    assumptionConfidence: "low" | "medium" | "high" | null;
    assumptionRequiresConfirmation: boolean;
  } | null;
  inference: {
    hypothesis: string;
    confidence: "low" | "medium" | "high";
    supportingEvidenceRefs: string[];
    counterevidenceRefs: string[];
    alternatives: Array<{ hypothesis: string; supportingEvidenceRefs: string[] }>;
    solutionOptions: Array<{
      title: string;
      mechanism: string;
      supportingEvidenceRefs: string[];
      effort: "low" | "medium" | "high";
      risk: "low" | "medium" | "high";
      tradeoff: string;
      reversibleFirstStep: string;
      successMeasure: string;
      assumptions: string[];
    }>;
    nextCheck: string;
    limitations: string[];
  } | null;
  suggestedQuestions: Array<{
    questionId: string;
    label: string;
    question: string;
    findingId: string | null;
    stageId: string | null;
  }>;
  limitations: ProcessStory["limitations"];
  findingAlgorithmVersion: string;
  generatedAt: string;
};

export function adaptProcessStory(story: ProcessStory): ProcessStoryViewModel {
  return {
    schemaVersion: story.schema_version,
    storyRevision: story.story_revision,
    storyProjection: story.story_projection,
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
      titleDe: finding.title_de,
      observedFact: finding.observed_fact,
      observedFactDe: finding.observed_fact_de,
      interpretation: finding.interpretation,
      severity: finding.severity,
      rankScore: finding.rank_score,
      confidence: finding.confidence,
      affectedCaseCount: finding.affected_case_count,
      affectedCaseIds: finding.affected_case_ids,
      stageIds: finding.stage_ids,
      evidenceRefs: finding.evidence_refs,
      limitations: finding.limitations,
      comparison: finding.comparison ? {
        typicalCaseCount: finding.comparison.typical_case_count,
        typicalMedianWaitingSeconds: finding.comparison.typical_median_waiting_seconds,
        flaggedCaseCount: finding.comparison.flagged_case_count,
        flaggedMedianWaitingSeconds: finding.comparison.flagged_median_waiting_seconds,
        reviewThresholdSeconds: finding.comparison.review_threshold_seconds,
        sampleCount: finding.comparison.sample_count ?? 0,
        p90WaitingSeconds: finding.comparison.p90_waiting_seconds ?? null,
        excludedCount: finding.comparison.excluded_count ?? 0,
        trend: finding.comparison.trend ?? [],
        typicalTopRoute: finding.comparison.typical_top_route ?? [],
        flaggedTopRoute: finding.comparison.flagged_top_route ?? [],
        segmentUnavailableReason: "segment_unavailable_reason" in finding.comparison
          ? finding.comparison.segment_unavailable_reason ?? null
          : trSegmentUnavailable(),
      } : null,
      segmentConcentration: finding.segment_concentration ? {
        attribute: finding.segment_concentration.attribute,
        value: finding.segment_concentration.value,
        affectedCaseCount: finding.segment_concentration.affected_case_count,
        segmentCaseCount: finding.segment_concentration.segment_case_count,
        affectedRate: finding.segment_concentration.affected_rate,
        baselineRate: finding.segment_concentration.baseline_rate,
        lift: finding.segment_concentration.lift,
        knownCaseCount: finding.segment_concentration.known_case_count,
        missingCaseCount: finding.segment_concentration.missing_case_count,
        affectedCaseIds: finding.segment_concentration.affected_case_ids,
        evidenceId: finding.segment_concentration.evidence_id,
      } : null,
    })),
    priorityFindingId: story.priority_finding_id,
    priority: {
      source: story.priority.source,
      status: story.priority.status,
      reason: story.priority.reason,
      alternativeFindingIds: story.priority.alternative_finding_ids,
    },
    businessContext: story.business_context ? {
      businessEntity: story.business_context.business_entity,
      completionActivities: story.business_context.completion_activities,
      negativeOutcomeActivities: story.business_context.negative_outcome_activities,
      confidence: story.business_context.confidence,
      reasoning: story.business_context.reasoning,
    } : null,
    terminalOutcomeSummary: story.terminal_outcome_summary ? {
      values: story.terminal_outcome_summary.values.map((value) => ({
        value: value.value,
        count: value.count,
        rate: value.rate,
        affectedItemIds: value.affected_item_ids,
        sourceEvidenceRefs: value.source_evidence_refs,
      })),
      inferredCompletionValues: story.terminal_outcome_summary.inferred_completion_values,
      completionAssumption: story.terminal_outcome_summary.completion_assumption,
      assumptionConfidence: story.terminal_outcome_summary.assumption_confidence,
      assumptionRequiresConfirmation: story.terminal_outcome_summary.assumption_requires_confirmation,
    } : null,
    inference: story.inference ? {
      hypothesis: story.inference.hypothesis,
      confidence: story.inference.confidence,
      supportingEvidenceRefs: story.inference.supporting_evidence_refs,
      counterevidenceRefs: story.inference.counterevidence_refs,
      alternatives: story.inference.alternatives.map((alternative) => ({
        hypothesis: alternative.hypothesis,
        supportingEvidenceRefs: alternative.supporting_evidence_refs,
      })),
      solutionOptions: story.inference.solution_options.map((solution) => ({
        title: solution.title,
        mechanism: solution.mechanism,
        supportingEvidenceRefs: solution.supporting_evidence_refs,
        effort: solution.effort,
        risk: solution.risk,
        tradeoff: solution.tradeoff,
        reversibleFirstStep: solution.reversible_first_step,
        successMeasure: solution.success_measure,
        assumptions: solution.assumptions,
      })),
      nextCheck: story.inference.next_check,
      limitations: story.inference.limitations,
    } : null,
    suggestedQuestions: story.suggested_questions.map((question) => ({
      questionId: question.question_id,
      label: question.label,
      question: question.question,
      findingId: question.finding_id,
      stageId: question.stage_id,
    })),
    limitations: story.limitations,
    findingAlgorithmVersion: story.provenance.finding_algorithm_version,
    generatedAt: story.generated_at,
  };
}

function trSegmentUnavailable(): string {
  return "Restart analysis to load segment availability for this saved result.";
}
