import { LoaderCircle } from "lucide-react";
import { presentToolProposal, toolProposalValidationIsValid } from "../../adapters/toolProposalAdapter";
import { tr } from "../../locale";
import type {
  ProposalValidationIssue,
  ToolEvidenceType,
  ToolProposalDecision,
  ToolProposalResponse,
} from "../../types/api";
import type { ToolProposalResourceStatus } from "./useToolProposalResource";

type ToolProposalPanelProps = {
  proposal: ToolProposalResponse | null;
  status: ToolProposalResourceStatus;
  error: string | null;
  notice?: string | null;
  onDecision: (decision: ToolProposalDecision) => Promise<void> | void;
  compact?: boolean;
};

export function ToolProposalPanel({
  proposal,
  status,
  error,
  notice,
  onDecision,
  compact = false,
}: ToolProposalPanelProps) {
  const presentation = presentToolProposal(proposal, status);
  const stored = proposal?.proposal;
  const spec = stored?.proposal;
  const report = stored?.validation_report;
  const issues = report?.issues ?? [];
  const validationPassed = proposal ? toolProposalValidationIsValid(proposal) : false;

  return (
    <section className={`tool-proposal-panel ${presentation.tone}${compact ? " compact agent-side-section decision-section" : ""}`}>
      <h3 aria-label={presentation.statusLabel}>{presentation.title}</h3>
      <p className="tool-proposal-description">{presentation.description}</p>

      {presentation.kind === "loading" && (
        <p aria-label={presentation.title} className="tool-proposal-loading">
          <LoaderCircle className="spin" size={15} /> {presentation.statusLabel}
        </p>
      )}

      {presentation.detailsVisible && spec && (
        <div className="tool-proposal-summary">
          <div>
            <strong>{tr("Proposed capability", "Vorgeschlagene Analysefunktion")}</strong>
            <span>{spec.description}</span>
            <code>{spec.name}</code>
          </div>
          <dl className="tool-proposal-detail-list">
            <div><dt>{tr("Why it is needed", "Warum sie benötigt wird")}</dt><dd>{spec.rationale}</dd></div>
            <div><dt>{tr("Method basis", "Methodische Grundlage")}</dt><dd>{spec.method_basis}</dd></div>
            <div><dt>{tr("Evidence needed", "Benötigte Nachweise")}</dt><dd>{spec.required_evidence.map(evidenceLabel).join(" · ") || tr("Not specified", "Nicht angegeben")}</dd></div>
            <div><dt>{tr("Tests planned", "Vorgesehene Tests")}</dt><dd>{spec.test_cases.length.toLocaleString()}</dd></div>
          </dl>

          <div className="tool-proposal-safety">
            <strong>{tr("Safety", "Sicherheit")}</strong>
            <span>{spec.safety_level === "read_only"
              ? tr("Read-only analysis · Does not execute business actions", "Schreibgeschützte Analyse · Führt keine Geschäftsaktionen aus")
              : safetyLabel(spec.safety_level)}</span>
            {spec.safety_constraints.length > 0 && (
              <ul>{spec.safety_constraints.map((constraint) => <li key={constraint}>{constraint}</li>)}</ul>
            )}
          </div>

          {spec.source_references.length > 0 && (
            <div className="tool-proposal-references">
              <strong>{tr("Sources", "Quellen")}</strong>
              <ul>{spec.source_references.slice(0, 3).map((reference) => <li key={reference}>{reference}</li>)}</ul>
              {spec.source_references.length > 3 && (
                <span>{tr(`${spec.source_references.length - 3} more sources`, `${spec.source_references.length - 3} weitere Quellen`)}</span>
              )}
            </div>
          )}
        </div>
      )}

      {proposal && (
        <div className={`tool-proposal-validation ${validationPassed ? "valid" : "invalid"}`}>
          <strong>{!validationPassed
            ? tr("Validation issues found", "Validierungsprobleme gefunden")
            : tr("Validation passed", "Validierung bestanden")}</strong>
          {issues.length > 0 ? (
            <ul>{issues.slice(0, 5).map((issue, index) => <ValidationIssue issue={issue} key={`${issue.field}-${index}`} />)}</ul>
          ) : !validationPassed ? (
            <span>{tr("Validation details are not available.", "Validierungsdetails sind nicht verfügbar.")}</span>
          ) : null}
          {issues.length > 5 && <span>{tr(`${issues.length - 5} more issues`, `${issues.length - 5} weitere Probleme`)}</span>}
        </div>
      )}

      <p className="tool-proposal-review-boundary">
        {tr(
          "Reviewing this proposal only saves a review state. It does not generate code, run a sandbox, register a tool, or rerun the current analysis.",
          "Die Prüfung speichert nur den Prüfstatus. Sie erzeugt keinen Code, startet keine Sandbox, registriert kein Tool und führt die aktuelle Analyse nicht erneut aus.",
        )}
      </p>

      {presentation.kind === "approved" && (
        <ul className="tool-proposal-implementation-status">
          <li>{tr("No implementation has started.", "Die Umsetzung wurde nicht gestartet.")}</li>
          <li>{tr("No code was generated.", "Es wurde kein Code erzeugt.")}</li>
          <li>{tr("No sandbox was run.", "Es wurde keine Sandbox ausgeführt.")}</li>
          <li>{tr("No tool was registered.", "Es wurde kein Tool registriert.")}</li>
          <li>{tr("The current analysis was not rerun.", "Die aktuelle Analyse wurde nicht erneut ausgeführt.")}</li>
        </ul>
      )}

      {error && <p className="tool-proposal-error" role="alert">{error}</p>}
      {notice && <p className="tool-proposal-notice" role="status">{notice}</p>}

      {(presentation.saveAllowed || presentation.rejectAllowed || presentation.skipAllowed) && (
        <div className="tool-proposal-actions">
          {presentation.saveAllowed && (
            <button disabled={status === "loading"} onClick={() => onDecision("approve")} type="button">
              {tr("Save for future implementation", "Für spätere Umsetzung speichern")}
            </button>
          )}
          {presentation.rejectAllowed && (
            <button className="ghost" disabled={status === "loading"} onClick={() => onDecision("reject")} type="button">
              {tr("Reject proposal", "Vorschlag ablehnen")}
            </button>
          )}
          {presentation.skipAllowed && (
            <button className="text-button" disabled={status === "loading"} onClick={() => onDecision("skip")} type="button">
              {tr("Review later", "Später prüfen")}
            </button>
          )}
        </div>
      )}
    </section>
  );
}

function ValidationIssue({ issue }: { issue: ProposalValidationIssue }) {
  return (
    <li className={`tool-proposal-issue ${issue.severity}`}>
      <strong>{issue.severity === "error" ? tr("Error", "Fehler") : tr("Warning", "Warnung")} · {issue.field}</strong>
      <span>{issue.message}</span>
    </li>
  );
}

function evidenceLabel(type: ToolEvidenceType): string {
  return {
    event_log: tr("Event log", "Ereignisprotokoll"),
    process_documentation: tr("Process documents", "Prozessdokumente"),
    external_web: tr("External web", "Externe Webquellen"),
    agent_inference: tr("Agent inference", "Agenteninterpretation"),
  }[type];
}

function safetyLabel(level: "read_only" | "proposes_action" | "execution_like"): string {
  return {
    read_only: tr("Read-only analysis", "Schreibgeschützte Analyse"),
    proposes_action: tr("Proposes actions", "Schlägt Aktionen vor"),
    execution_like: tr("Execution-like", "Ausführungsähnlich"),
  }[level];
}
