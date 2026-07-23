import { apiFetch } from "./client";
import type { ApprovalResponse } from "../types/api";

export function getApproval(approvalId: string): Promise<ApprovalResponse> {
  return apiFetch<ApprovalResponse>(`/api/approvals/${approvalId}`);
}

export function decideApproval(
  approvalId: string,
  decision: "approve" | "reject" | "skip",
): Promise<ApprovalResponse> {
  return apiFetch<ApprovalResponse>(`/api/approvals/${approvalId}/decision`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision }),
  });
}
