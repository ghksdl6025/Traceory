import { useCallback, useEffect, useRef, useState } from "react";
import { toolProposalValidationIsValid } from "../../adapters/toolProposalAdapter";
import { decideToolProposal, getToolProposal } from "../../api/toolProposals";
import { ApiError } from "../../api/client";
import { tr } from "../../locale";
import type { ToolProposalDecision, ToolProposalResponse } from "../../types/api";

export type ToolProposalResourceStatus = "idle" | "loading" | "loaded" | "error";

export function useToolProposalResource(proposalId: string | null) {
  const [proposal, setProposal] = useState<ToolProposalResponse | null>(null);
  const [status, setStatus] = useState<ToolProposalResourceStatus>("idle");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const proposalIdRef = useRef<string | null>(proposalId);
  const requestSequenceRef = useRef(0);
  const decisionInFlightRef = useRef(false);

  const load = useCallback(async (id: string, keepProposal = false, clearNotice = true) => {
    const sequence = ++requestSequenceRef.current;
    if (!keepProposal) setProposal(null);
    setStatus("loading");
    setError(null);
    if (clearNotice) setNotice(null);
    try {
      const response = await getToolProposal(id);
      if (sequence !== requestSequenceRef.current || proposalIdRef.current !== id) return false;
      setProposal(response);
      setStatus("loaded");
      return true;
    } catch (loadError) {
      if (sequence !== requestSequenceRef.current || proposalIdRef.current !== id) return false;
      setProposal(null);
      setStatus("error");
      setError(toolProposalErrorMessage(loadError));
      return false;
    }
  }, []);

  useEffect(() => {
    proposalIdRef.current = proposalId;
    requestSequenceRef.current += 1;
    decisionInFlightRef.current = false;
    setNotice(null);
    if (!proposalId) {
      setProposal(null);
      setStatus("idle");
      setError(null);
      return;
    }
    void load(proposalId);
  }, [proposalId, load]);

  const reset = useCallback(() => {
    proposalIdRef.current = null;
    requestSequenceRef.current += 1;
    decisionInFlightRef.current = false;
    setProposal(null);
    setStatus("idle");
    setError(null);
    setNotice(null);
  }, []);

  const reload = useCallback(async () => {
    const id = proposalIdRef.current;
    if (id) await load(id, true);
  }, [load]);

  const submitDecision = useCallback(async (decision: ToolProposalDecision) => {
    const id = proposalIdRef.current;
    if (
      !id
      || !proposal
      || status === "loading"
      || decisionInFlightRef.current
      || !decisionAllowed(proposal, decision)
    ) return;

    decisionInFlightRef.current = true;
    const sequence = ++requestSequenceRef.current;
    setStatus("loading");
    setError(null);
    setNotice(null);
    try {
      const response = await decideToolProposal(id, decision);
      if (sequence !== requestSequenceRef.current || proposalIdRef.current !== id) return;
      setProposal(response);
      setStatus("loaded");
      if (decision === "approve") {
        setNotice(tr("Saved for future implementation. No code was generated.", "Für spätere Umsetzung gespeichert. Es wurde kein Code erzeugt."));
      } else if (decision === "skip") {
        setNotice(tr("No decision was made. You can return to this proposal later.", "Es wurde keine Entscheidung getroffen. Sie können später zu diesem Vorschlag zurückkehren."));
      }
    } catch (decisionError) {
      if (sequence !== requestSequenceRef.current || proposalIdRef.current !== id) return;
      if (decisionError instanceof ApiError && decisionError.status === 409) {
        const code = apiErrorCode(decisionError);
        const loaded = await load(id, true, false);
        if (!loaded || proposalIdRef.current !== id) return;
        setNotice(code === "tool_proposal_not_reviewable"
          ? tr("This proposal cannot be saved until its validation issues are resolved.", "Dieser Vorschlag kann erst nach Behebung der Validierungsprobleme gespeichert werden.")
          : tr("This proposal changed elsewhere. The latest state is shown.", "Dieser Vorschlag wurde an anderer Stelle geändert. Der aktuelle Stand wird angezeigt."));
      } else {
        setStatus("error");
        setError(toolProposalErrorMessage(decisionError));
      }
    } finally {
      if (proposalIdRef.current === id) decisionInFlightRef.current = false;
    }
  }, [load, proposal, status]);

  return { proposal, status, error, notice, submitDecision, reload, reset };
}

function decisionAllowed(proposal: ToolProposalResponse, decision: ToolProposalDecision): boolean {
  if (proposal.status === "proposed") {
    return decision !== "approve" || toolProposalValidationIsValid(proposal);
  }
  return proposal.status === "needs_revision" && decision !== "approve";
}

function apiErrorCode(error: ApiError): string | null {
  if (!error.detail || typeof error.detail !== "object") return null;
  const detail = (error.detail as { detail?: unknown }).detail;
  if (!detail || typeof detail !== "object") return null;
  const code = (detail as { error_code?: unknown }).error_code;
  return typeof code === "string" ? code : null;
}

function toolProposalErrorMessage(error: unknown): string {
  return error instanceof ApiError && error.status === 404
    ? tr("Proposal could not be found.", "Vorschlag wurde nicht gefunden.")
    : tr("Could not load capability proposal.", "Vorschlag für Analysefunktion konnte nicht geladen werden.");
}
