import { apiFetch } from "./client";
import type { RuntimeQueryResponse } from "../types/api";

export function submitRuntimeQuery(
  logId: string,
  question: string,
): Promise<RuntimeQueryResponse> {
  return apiFetch<RuntimeQueryResponse>("/api/runtime/query", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ log_id: logId, question, execution_mode: "background" }),
  });
}
