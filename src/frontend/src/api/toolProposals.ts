import { apiFetch } from "./client";
import type { ToolProposalDecision, ToolProposalResponse } from "../types/api";

export function getToolProposal(proposalId: string): Promise<ToolProposalResponse> {
  return apiFetch<ToolProposalResponse>(`/api/tool-proposals/${proposalId}`);
}

export function decideToolProposal(
  proposalId: string,
  decision: ToolProposalDecision,
  comment?: string,
): Promise<ToolProposalResponse> {
  return apiFetch<ToolProposalResponse>(`/api/tool-proposals/${proposalId}/decision`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision, ...(comment?.trim() ? { comment: comment.trim() } : {}) }),
  });
}
