import { apiFetch } from "./client";
import type { ToolProposalResponse } from "../types/api";

export function getToolProposal(proposalId: string): Promise<ToolProposalResponse> {
  return apiFetch<ToolProposalResponse>(`/api/tool-proposals/${proposalId}`);
}

export function decideToolProposal(
  proposalId: string,
  decision: "approve" | "reject" | "skip",
): Promise<ToolProposalResponse> {
  return apiFetch<ToolProposalResponse>(`/api/tool-proposals/${proposalId}/decision`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision }),
  });
}
