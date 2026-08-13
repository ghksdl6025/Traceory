import { presentApproval, type ApprovalPresentationKind } from "../../adapters/approvalAdapter";
import { presentRunOutcome, type RunOutcomeSnapshot } from "../../adapters/runAdapter";
import { presentToolProposal, type ToolProposalPresentationKind } from "../../adapters/toolProposalAdapter";
import { tr } from "../../locale";
import type { ReactNode } from "react";
import { ApprovalPanel } from "../approval/ApprovalPanel";
import type { useApprovalResource } from "../approval/useApprovalResource";
import { ToolProposalPanel } from "../tool-proposal/ToolProposalPanel";
import type { useToolProposalResource } from "../tool-proposal/useToolProposalResource";
import "./StoryConversation.css";

export type ConversationMessage = {
  role: "user" | "assistant";
  text: string;
  evidenceSummary?: ConversationEvidenceSummary | null;
  runId?: string;
  runOutcome?: RunOutcomeSnapshot;
  approvalId?: string;
  toolProposalId?: string;
};

export type ConversationEvidenceSummary = {
  affectedCountLabel: string;
  affectedItemsHref: string;
  affectedLabel: string;
  affectedSeconds: number | null;
  affectedValue: string;
  correctionHref: string;
  evidenceHref: string;
  typicalLabel: string;
  typicalSeconds: number | null;
  typicalValue: string;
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

function InlineAnswerText({ text }: { text: string }) {
  const linkPattern = /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)|(https?:\/\/[^\s]+)/g;
  const parts: ReactNode[] = [];
  let cursor = 0;
  for (const match of text.matchAll(linkPattern)) {
    const index = match.index ?? 0;
    if (index > cursor) parts.push(text.slice(cursor, index));
    const href = match[2] ?? match[3];
    const label = match[1] ?? href;
    parts.push(<a href={href} key={`${index}-${href}`} rel="noreferrer" target="_blank">{label}</a>);
    cursor = index + match[0].length;
  }
  if (cursor < text.length) parts.push(text.slice(cursor));
  return <>{parts}</>;
}

function MessageText({ text }: { text: string }) {
  const paragraphs = text.split(/\r?\n\s*\r?\n/).filter(Boolean);
  if (paragraphs.length > 1) {
    return <>{paragraphs.map((paragraph, index) => <MessageText key={`${index}-${paragraph}`} text={paragraph} />)}</>;
  }
  const lines = text.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
  if (lines.length > 0 && lines.every((line) => line.startsWith("- "))) {
    const parsed = lines.map((line) => line.slice(2).match(/^([^:]{1,40}):\s+(.+)$/));
    if (parsed.every(Boolean)) {
      const sections = new Map<string, string[]>();
      parsed.forEach((match) => {
        const label = match?.[1] ?? "";
        sections.set(label, [...(sections.get(label) ?? []), match?.[2] ?? ""]);
      });
      return (
        <div className="process-story-answer-sections">
          {[...sections].map(([label, items]) => (
            <section key={label}>
              <h3>{label}</h3>
              {items.length === 1 ? <p><InlineAnswerText text={items[0]} /></p> : <ul>{items.map((item, itemIndex) => <li key={`${itemIndex}-${item}`}><InlineAnswerText text={item} /></li>)}</ul>}
            </section>
          ))}
        </div>
      );
    }
    return <ul className="process-story-answer-list">{lines.map((line, index) => <li key={`${index}-${line}`}><InlineAnswerText text={line.slice(2)} /></li>)}</ul>;
  }
  return <p><InlineAnswerText text={text} /></p>;
}

function EvidenceSummary({ summary }: { summary: ConversationEvidenceSummary }) {
  const maximum = Math.max(summary.typicalSeconds ?? 0, summary.affectedSeconds ?? 0, 1);
  return (
    <details className="process-story-answer-evidence">
      <summary>{tr("Evidence used for this answer", "Für diese Antwort verwendete Nachweise")}</summary>
      <div>
        <h3>{tr("Evidence at a glance", "Nachweise auf einen Blick")}</h3>
        <p>{summary.affectedCountLabel}</p>
      </div>
      {(summary.typicalSeconds != null || summary.affectedSeconds != null) && (
        <table>
          <caption className="sr-only">{tr("Median waiting-time comparison", "Vergleich der medianen Wartezeit")}</caption>
          <thead><tr><th scope="col">{tr("Group", "Gruppe")}</th><th scope="col">{tr("Median wait", "Median der Wartezeit")}</th><th className="sr-only" scope="col">{tr("Relative comparison", "Relativer Vergleich")}</th></tr></thead>
          <tbody>
            <tr><th scope="row">{summary.typicalLabel}</th><td>{summary.typicalValue}</td><td><meter aria-label={`${summary.typicalLabel}: ${summary.typicalValue}`} max={maximum} value={summary.typicalSeconds ?? 0} /></td></tr>
            <tr><th scope="row">{summary.affectedLabel}</th><td>{summary.affectedValue}</td><td><meter aria-label={`${summary.affectedLabel}: ${summary.affectedValue}`} max={maximum} value={summary.affectedSeconds ?? 0} /></td></tr>
          </tbody>
        </table>
      )}
      <nav aria-label={tr("Answer actions", "Aktionen zur Antwort")} className="process-story-answer-actions">
        <a className="button-link ghost" href={summary.affectedItemsHref}>{tr("View affected items", "Betroffene Vorgänge anzeigen")}</a>
        <a className="button-link ghost" href={summary.evidenceHref}>{tr("View evidence and source rows", "Nachweise und Quelldaten anzeigen")}</a>
        <a className="button-link ghost" href={summary.correctionHref}>{tr("Correct this explanation", "Diese Erklärung korrigieren")}</a>
      </nav>
    </details>
  );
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
    <div className="process-story-conversation">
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
            {message.role === "assistant"
              ? <div aria-atomic="true" aria-live="polite"><MessageText text={message.text} /></div>
              : <MessageText text={message.text} />}
            {outcome && (
              <div className="message-result">
                <span className={`message-result-status ${outcome.tone}`}>{outcome.label}</span>
                {outcome.description && <small>{outcome.description}</small>}
              </div>
            )}
            {message.role === "assistant" && message.evidenceSummary && <EvidenceSummary summary={message.evidenceSummary} />}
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
