import { apiFetch } from "./client";
import type { CaseFilterContext, RuntimeQueryResponse } from "../types/api";

export function submitRuntimeQuery(
  logId: string,
  question: string,
  conversationId?: string | null,
  filterContext: CaseFilterContext = {},
): Promise<RuntimeQueryResponse> {
  const useWebEvidence = /\b(web|internet|online|external|market|industry|benchmark)\b/i.test(
    question,
  );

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
        use_web_evidence: useWebEvidence,
        force_web_followup: useWebEvidence,
      },
    }),
  });
}
