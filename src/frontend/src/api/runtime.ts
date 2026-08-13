import { apiFetch } from "./client";
import { getAppLocale } from "../locale";
import type { CaseFilterContext, RuntimeQueryResponse } from "../types/api";

export type RuntimeWebEvidenceMode = "disabled" | "auto" | "required";

export type ProcessStoryRuntimeSelection = {
  journeyId: string;
  storyRevision: string;
  storyProjection: "base" | "ai_priority";
  activeStageId?: string | null;
  activeFindingId?: string | null;
  activeCaseId?: string | null;
  webEvidenceMode?: RuntimeWebEvidenceMode;
};

export function submitRuntimeQuery(
  logId: string,
  question: string,
  conversationId?: string | null,
  filterContext: CaseFilterContext = {},
  processStorySelection?: ProcessStoryRuntimeSelection,
): Promise<RuntimeQueryResponse> {
  return apiFetch<RuntimeQueryResponse>("/api/runtime/query", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      log_id: logId,
      question,
      execution_mode: "background",
      conversation_id: conversationId,
      filter_context: filterContext,
      options: {
        web_evidence_mode: processStorySelection?.webEvidenceMode ?? "auto",
        response_language: getAppLocale() === "de" ? "German" : "English",
        ...(processStorySelection && {
          journey_id: processStorySelection.journeyId,
          story_revision: processStorySelection.storyRevision,
          story_projection: processStorySelection.storyProjection,
          active_stage_id: processStorySelection.activeStageId,
          active_finding_id: processStorySelection.activeFindingId,
          active_case_id: processStorySelection.activeCaseId,
        }),
      },
    }),
  });
}
