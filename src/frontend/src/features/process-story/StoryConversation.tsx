import { presentApproval, type ApprovalPresentationKind } from "../../adapters/approvalAdapter";
import { presentRunOutcome, type RunOutcomeSnapshot } from "../../adapters/runAdapter";
import { presentToolProposal, type ToolProposalPresentationKind } from "../../adapters/toolProposalAdapter";
import { tr } from "../../locale";
import { ApprovalPanel } from "../approval/ApprovalPanel";
import type { useApprovalResource } from "../approval/useApprovalResource";
import { ToolProposalPanel } from "../tool-proposal/ToolProposalPanel";
import type { useToolProposalResource } from "../tool-proposal/useToolProposalResource";
import "./StoryConversation.css";

export type ConversationMessage = {
  role: "user" | "assistant";
  text: string;
  runId?: string;
  runOutcome?: RunOutcomeSnapshot;
  approvalId?: string;
  toolProposalId?: string;
};

type StoryConversationProps = {
  messages: ConversationMessage[];
  selectedApprovalId: string | null;
  selectedToolProposalId: string | null;
  approvalResource: ReturnType<typeof useApprovalResource>;
  toolProposalResource: ReturnType<typeof useToolProposalResource>;
  onSelectApproval: (approvalId: string | null) => void;
  onSelectToolProposal: (toolProposalId: string | null) => void;
};

function approvalReviewLabel(kind: ApprovalPresentationKind | null): string {
  if (kind === "pending") return tr("Approval needed", "Freigabe erforderlich");
  if (kind === "approved") return tr("View simulation result", "Simulationsergebnis anzeigen");
  if (kind === "rejected") return tr("View rejected simulation", "Abgelehnte Simulation anzeigen");
  if (kind === "approved_missing_execution") return tr("Complete simulation", "Simulation abschließen");
  return tr("Review approval", "Freigabe prüfen");
}

function toolProposalReviewLabel(kind: ToolProposalPresentationKind | null): string {
  if (kind === "loading") return tr("Loading capability proposal", "Vorschlag für Analysefunktion wird geladen");
  if (kind === "not_reviewable" || kind === "needs_revision") return tr("Review validation issues", "Validierungsprobleme prüfen");
  if (kind === "approved") return tr("View saved proposal", "Gespeicherten Vorschlag anzeigen");
  if (kind === "rejected") return tr("View rejected proposal", "Abgelehnten Vorschlag anzeigen");
  if (kind === "registered") return tr("View registered capability", "Registrierte Analysefunktion anzeigen");
  return tr("Review capability proposal", "Vorschlag für Analysefunktion prüfen");
}

export function StoryConversation({
  messages,
  selectedApprovalId,
  selectedToolProposalId,
  approvalResource,
  toolProposalResource,
  onSelectApproval,
  onSelectToolProposal,
}: StoryConversationProps) {
  if (messages.length === 0) return null;
  return (
    <div className="process-story-conversation" aria-live="polite">
      {messages.map((message, index) => {
        const outcome = message.runOutcome ? presentRunOutcome(message.runOutcome) : null;
        const approvalSelected = Boolean(message.approvalId && message.approvalId === selectedApprovalId);
        const approvalPresentation = approvalSelected ? presentApproval(approvalResource.approval, approvalResource.status) : null;
        const toolProposalSelected = Boolean(message.toolProposalId && message.toolProposalId === selectedToolProposalId);
        const toolProposalPresentation = toolProposalSelected ? presentToolProposal(toolProposalResource.proposal, toolProposalResource.status) : null;
        const toolProposalPanelId = `process-story-tool-proposal-${message.runId ?? index}`;
        return (
          <article className={`process-story-message-bubble ${message.role}`} key={`${message.role}-${message.runId ?? index}`}>
            <strong>{message.role === "user" ? tr("You", "Sie") : "Traceory"}</strong>
            <p>{message.text}</p>
            {outcome && <span aria-label={outcome.label} className={`message-result-status ${outcome.tone}`} title={outcome.description || outcome.label}>{outcome.label}</span>}
            {message.approvalId && (
              <button aria-label={approvalSelected ? tr("Close approval details", "Freigabedetails schließen") : tr("Review approval", "Freigabe prüfen")} className="process-story-approval-toggle ghost" onClick={() => onSelectApproval(approvalSelected ? null : message.approvalId ?? null)} type="button">
                {approvalReviewLabel(approvalPresentation?.kind ?? null)}
              </button>
            )}
            {approvalSelected && <ApprovalPanel approval={approvalResource.approval} error={approvalResource.error} onDecision={approvalResource.submitDecision} status={approvalResource.status} />}
            {message.toolProposalId && (
              <button aria-controls={toolProposalSelected ? toolProposalPanelId : undefined} aria-expanded={toolProposalSelected} className="process-story-tool-proposal-toggle ghost" onClick={() => onSelectToolProposal(toolProposalSelected ? null : message.toolProposalId ?? null)} title={toolProposalReviewLabel(toolProposalPresentation?.kind ?? null)} type="button">
                {toolProposalSelected ? tr("Close proposal details", "Vorschlagsdetails schließen") : tr("Review capability proposal", "Vorschlag für Analysefunktion prüfen")}
              </button>
            )}
            {toolProposalSelected && (
              <div className="process-story-tool-proposal-panel" id={toolProposalPanelId}>
                <ToolProposalPanel compact error={toolProposalResource.error} notice={toolProposalResource.notice} onDecision={toolProposalResource.submitDecision} proposal={toolProposalResource.proposal} status={toolProposalResource.status} />
                {toolProposalResource.error && <button className="process-story-tool-proposal-retry text-button" onClick={toolProposalResource.reload} type="button">{tr("Try loading proposal again", "Vorschlag erneut laden")}</button>}
              </div>
            )}
          </article>
        );
      })}
    </div>
  );
}
