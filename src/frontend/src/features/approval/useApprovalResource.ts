import { useCallback, useEffect, useRef, useState } from "react";
import { decideApproval, getApproval } from "../../api/approvals";
import { ApiError } from "../../api/client";
import { tr } from "../../locale";
import type { ApprovalDecision, ApprovalResponse } from "../../types/api";

export type ApprovalResourceStatus = "idle" | "loading" | "loaded" | "error";

export function useApprovalResource(approvalId: string | null) {
  const [approval, setApproval] = useState<ApprovalResponse | null>(null);
  const [status, setStatus] = useState<ApprovalResourceStatus>("idle");
  const [error, setError] = useState<string | null>(null);
  const approvalIdRef = useRef<string | null>(approvalId);
  const requestSequenceRef = useRef(0);
  const decisionInFlightRef = useRef(false);

  const load = useCallback(async (id: string, keepApproval = false) => {
    const sequence = ++requestSequenceRef.current;
    if (!keepApproval) setApproval(null);
    setStatus("loading");
    setError(null);
    try {
      const response = await getApproval(id);
      if (sequence !== requestSequenceRef.current || approvalIdRef.current !== id) return;
      setApproval(response);
      setStatus("loaded");
    } catch (loadError) {
      if (sequence !== requestSequenceRef.current || approvalIdRef.current !== id) return;
      setApproval(null);
      setStatus("error");
      setError(approvalErrorMessage(loadError));
    }
  }, []);

  useEffect(() => {
    approvalIdRef.current = approvalId;
    requestSequenceRef.current += 1;
    decisionInFlightRef.current = false;
    if (!approvalId) {
      setApproval(null);
      setStatus("idle");
      setError(null);
      return;
    }
    void load(approvalId);
  }, [approvalId, load]);

  const reset = useCallback(() => {
    approvalIdRef.current = null;
    requestSequenceRef.current += 1;
    decisionInFlightRef.current = false;
    setApproval(null);
    setStatus("idle");
    setError(null);
  }, []);

  const reload = useCallback(async () => {
    const id = approvalIdRef.current;
    if (id) await load(id, true);
  }, [load]);

  const submitDecision = useCallback(async (decision: ApprovalDecision) => {
    const id = approvalIdRef.current;
    const pendingDecision = approval?.status === "pending";
    const approvedRecovery = approval?.status === "approved"
      && !approval.action_execution_result
      && decision === "approve";
    if (!id || status === "loading" || decisionInFlightRef.current || (!pendingDecision && !approvedRecovery)) return;

    decisionInFlightRef.current = true;
    setStatus("loading");
    setError(null);
    try {
      const response = await decideApproval(id, decision);
      if (approvalIdRef.current !== id) return;
      setApproval(response);
      setStatus("loaded");
    } catch (decisionError) {
      if (approvalIdRef.current !== id) return;
      if (decisionError instanceof ApiError && decisionError.status === 409) {
        try {
          const latest = await getApproval(id);
          if (approvalIdRef.current !== id) return;
          setApproval(latest);
          setStatus("loaded");
          setError(tr("This approval changed elsewhere. The latest state is shown.", "Diese Freigabe wurde an anderer Stelle geändert. Der aktuelle Stand wird angezeigt."));
        } catch (reloadError) {
          if (approvalIdRef.current !== id) return;
          setApproval(null);
          setStatus("error");
          setError(approvalErrorMessage(reloadError));
        }
      } else {
        setStatus("error");
        setError(approvalErrorMessage(decisionError));
      }
    } finally {
      if (approvalIdRef.current === id) decisionInFlightRef.current = false;
    }
  }, [approval, status]);

  return { approval, status, error, submitDecision, reload, reset };
}

function approvalErrorMessage(error: unknown): string {
  return error instanceof ApiError && error.status === 404
    ? tr("Approval could not be found.", "Freigabe wurde nicht gefunden.")
    : tr("Could not load approval.", "Freigabe konnte nicht geladen werden.");
}
