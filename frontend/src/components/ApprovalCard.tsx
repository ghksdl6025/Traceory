import { useState } from "react";
import { decideApproval } from "../api/approvals";
import type { ApprovalResponse } from "../types/api";
import ErrorMessage from "./ErrorMessage";

type Props = {
  approvalId?: string | null;
};

export default function ApprovalCard({ approvalId }: Props) {
  const [result, setResult] = useState<ApprovalResponse | null>(null);
  const [error, setError] = useState<unknown>(null);
  if (!approvalId) return null;

  async function decide(decision: "approve" | "reject" | "skip") {
    setError(null);
    try {
      setResult(await decideApproval(approvalId!, decision));
    } catch (exc) {
      setError(exc);
    }
  }

  return (
    <section className="panel warning">
      <h2>Approval required</h2>
      <p>Approval ID: {approvalId}</p>
      <p className="muted">
        This app currently simulates approved actions only. It does not send emails, update ERP systems, write databases, or trigger production RPA.
      </p>
      <div className="row">
        <button onClick={() => decide("approve")}>Approve simulation</button>
        <button className="secondary" onClick={() => decide("reject")}>Reject</button>
        <button className="secondary" onClick={() => decide("skip")}>Skip</button>
      </div>
      {result && <pre>{JSON.stringify(result, null, 2)}</pre>}
      <ErrorMessage error={error} />
    </section>
  );
}
