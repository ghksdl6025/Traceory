import { useState } from "react";
import { decideToolProposal } from "../api/toolProposals";
import type { ToolProposalResponse } from "../types/api";
import ErrorMessage from "./ErrorMessage";

type Props = {
  proposalId?: string | null;
};

export default function ToolProposalCard({ proposalId }: Props) {
  const [result, setResult] = useState<ToolProposalResponse | null>(null);
  const [error, setError] = useState<unknown>(null);
  if (!proposalId) return null;

  async function decide(decision: "approve" | "reject" | "skip") {
    setError(null);
    try {
      setResult(await decideToolProposal(proposalId!, decision));
    } catch (exc) {
      setError(exc);
    }
  }

  return (
    <section className="panel">
      <h2>Tool proposal</h2>
      <p>Proposal ID: {proposalId}</p>
      <p className="muted">
        The agent identified a missing analysis capability. Approval records the decision; automatic custom tool implementation remains gated by validation and sandboxing.
      </p>
      <div className="row">
        <button onClick={() => decide("approve")}>Approve</button>
        <button className="secondary" onClick={() => decide("reject")}>Reject</button>
        <button className="secondary" onClick={() => decide("skip")}>Skip</button>
      </div>
      {result && <pre>{JSON.stringify(result, null, 2)}</pre>}
      <ErrorMessage error={error} />
    </section>
  );
}
