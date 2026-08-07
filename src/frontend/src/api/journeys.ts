import { apiFetch } from "./client";
import type { ProcessStory } from "../features/process-story/types";
import { getAppLocale, type AppLocale } from "../locale";
import type {
  JourneyStep,
  JourneyStepPreviewResponse,
  JourneyRecord,
  FindingReviewRequest,
  FindingRemeasureResponse,
  KnowledgeGraphResponse,
  JourneyRecipe,
  JourneyRecipeCompatibility,
  ProcessDraftResponse,
  ProcessAssistanceResponse,
  RelationshipSuggestionsResponse,
} from "../types/api";


export function createJourney(logIds: string[]): Promise<JourneyRecord> {
  return apiFetch<JourneyRecord>("/api/journeys", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ log_ids: logIds }),
  });
}

export function getJourneyStepSuggestions(
  journeyId: string,
): Promise<JourneyStepPreviewResponse> {
  return apiFetch<JourneyStepPreviewResponse>(
    `/api/journeys/${journeyId}/step-suggestions`,
  );
}

export function previewJourneySteps(
  journeyId: string,
  steps: JourneyStep[],
): Promise<JourneyStepPreviewResponse> {
  return apiFetch<JourneyStepPreviewResponse>(`/api/journeys/${journeyId}/step-preview`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ steps }),
  });
}

export function confirmJourneySteps(
  journeyId: string,
  steps: JourneyStep[],
): Promise<JourneyRecord> {
  return apiFetch<JourneyRecord>(`/api/journeys/${journeyId}/steps`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ steps }),
  });
}

export function markJourneyInvestigationReviewed(
  journeyId: string,
): Promise<JourneyRecord> {
  return apiFetch<JourneyRecord>(`/api/journeys/${journeyId}/investigation-reviewed`, {
    method: "POST",
  });
}

export function buildJourney(
  journeyId: string,
  candidate?: { sourceLogIds: string[]; suggestionIds: string[]; steps: JourneyStep[] },
): Promise<JourneyRecord> {
  return apiFetch<JourneyRecord>(`/api/journeys/${journeyId}/build`, {
    method: "POST",
    ...(candidate && {
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        source_log_ids: candidate.sourceLogIds,
        suggestion_ids: candidate.suggestionIds,
        steps: candidate.steps,
      }),
    }),
  });
}

export function getJourney(journeyId: string): Promise<JourneyRecord> {
  return apiFetch<JourneyRecord>(`/api/journeys/${journeyId}`);
}

export function getJourneyByGeneratedLog(logId: string): Promise<JourneyRecord> {
  return apiFetch<JourneyRecord>(`/api/journeys/by-generated-log/${logId}`);
}

export function saveFindingReview(
  journeyId: string,
  findingId: string,
  request: FindingReviewRequest,
): Promise<JourneyRecord> {
  return apiFetch<JourneyRecord>(`/api/journeys/${journeyId}/finding-reviews/${findingId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });
}

export function clearFindingReview(journeyId: string, findingId: string): Promise<JourneyRecord> {
  return apiFetch<JourneyRecord>(`/api/journeys/${journeyId}/finding-reviews/${findingId}`, {
    method: "DELETE",
  });
}

export function remeasureFinding(
  journeyId: string,
  findingId: string,
  followupLogId: string,
): Promise<FindingRemeasureResponse> {
  return apiFetch<FindingRemeasureResponse>(`/api/journeys/${journeyId}/finding-reviews/${findingId}/remeasure`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ followup_log_id: followupLogId }),
  });
}

export function setJourneySourcePurpose(
  journeyId: string,
  logId: string,
  purpose: "process_steps" | "descriptive_attributes" | "excluded",
): Promise<JourneyRecord> {
  return apiFetch<JourneyRecord>(`/api/journeys/${journeyId}/sources/${logId}/purpose`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ purpose }),
  });
}

export function validateJourneyAttributeMapping(
  journeyId: string,
  request: { source_log_id: string; source_identifier_column: string; attribute_columns: string[]; output_labels?: Record<string, string>; source_log_ids: string[]; relationship_suggestion_ids: string[] },
): Promise<JourneyRecord> {
  return apiFetch<JourneyRecord>(`/api/journeys/${journeyId}/attribute-mapping`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(request),
  });
}

export function getRelationshipSuggestions(
  journeyId: string,
): Promise<RelationshipSuggestionsResponse> {
  return apiFetch<RelationshipSuggestionsResponse>(
    `/api/journeys/${journeyId}/relationship-suggestions`,
  );
}

export function getProcessDraft(journeyId: string): Promise<ProcessDraftResponse> {
  return apiFetch<ProcessDraftResponse>(`/api/journeys/${journeyId}/process-draft`);
}

export function getJourneyKnowledgeGraph(
  journeyId: string,
): Promise<KnowledgeGraphResponse> {
  return apiFetch<KnowledgeGraphResponse>(`/api/journeys/${journeyId}/knowledge-graph`);
}

export function getProcessAssistance(
  journeyId: string,
  desiredProcess = "",
): Promise<ProcessAssistanceResponse> {
  return apiFetch<ProcessAssistanceResponse>(
    `/api/journeys/${journeyId}/process-assistance`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        desired_process: desiredProcess || null,
        language: getAppLocale() === "de" ? "German" : "English",
      }),
    },
  );
}

export function getProcessStory(journeyId: string, aiPriority = false, locale: AppLocale = getAppLocale()): Promise<ProcessStory> {
  const query = aiPriority ? `?ai_priority=true&language=${locale === "de" ? "German" : "English"}` : "";
  return apiFetch<ProcessStory>(`/api/journeys/${journeyId}/process-story${query}`);
}

export function getLogProcessStory(logId: string, aiPriority = false, locale: AppLocale = getAppLocale()): Promise<ProcessStory> {
  const query = aiPriority ? `?ai_priority=true&language=${locale === "de" ? "German" : "English"}` : "";
  return apiFetch<ProcessStory>(`/api/logs/${logId}/process-story${query}`);
}

export function confirmJourneyRelationship(
  journeyId: string,
  suggestionIds: string[],
  rejectedSuggestionIds: string[] = [],
  anchorLogId?: string | null,
): Promise<JourneyRecord> {
  return apiFetch<JourneyRecord>(`/api/journeys/${journeyId}/relationship`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      suggestion_ids: suggestionIds,
      rejected_suggestion_ids: rejectedSuggestionIds,
      anchor_log_id: anchorLogId ?? null,
    }),
  });
}

export function getJourneyRecipeOptions(
  journeyId: string,
): Promise<JourneyRecipeCompatibility[]> {
  return apiFetch<JourneyRecipeCompatibility[]>(
    `/api/journeys/${journeyId}/recipe-options`,
  );
}

export function saveJourneyRecipe(journeyId: string): Promise<JourneyRecipe> {
  return apiFetch<JourneyRecipe>(`/api/journeys/${journeyId}/recipe`, {
    method: "POST",
  });
}

export function applyJourneyRecipe(
  journeyId: string,
  recipeId: string,
): Promise<JourneyRecord> {
  return apiFetch<JourneyRecord>(
    `/api/journeys/${journeyId}/recipes/${recipeId}/apply`,
    { method: "POST" },
  );
}

export function undoJourney(journeyId: string): Promise<JourneyRecord> {
  return apiFetch<JourneyRecord>(`/api/journeys/${journeyId}/undo`, {
    method: "POST",
  });
}
