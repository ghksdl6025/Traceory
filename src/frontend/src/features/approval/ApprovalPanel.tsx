import { LoaderCircle } from "lucide-react";
import { approvalActionLabel, presentApproval } from "../../adapters/approvalAdapter";
import { localeTag, tr } from "../../locale";
import type { ApprovalDecision, ApprovalResponse } from "../../types/api";
import { ErrorMessage } from "../../workbench/WorkbenchUi";
import type { ApprovalResourceStatus } from "./useApprovalResource";

type ApprovalPanelProps = {
  approval: ApprovalResponse | null;
  status: ApprovalResourceStatus;
  error: string | null;
  onDecision: (decision: ApprovalDecision) => Promise<void> | void;
  compact?: boolean;
};

export function ApprovalPanel({ approval, status, error, onDecision, compact = false }: ApprovalPanelProps) {
  const presentation = presentApproval(approval, status);
  const record = approval?.approval;
  const execution = approval?.action_execution_result;
  const unsafeExecution = Boolean(
    execution && !execution.simulation_only
    || execution?.real_execution_performed
    || execution?.business_action_executed
    || approval?.production_executed,
  );

  return (
    <section className={`approval-panel approval-card ${presentation.tone}${compact ? " compact agent-side-section decision-section" : ""}`}>
      <h3>{presentation.title}</h3>
      <p className="agent-side-copy">{presentation.description}</p>
      {presentation.kind === "loading" && (
        <p aria-label={tr("Loading approval", "Freigabe wird geladen")} className="approval-loading"><LoaderCircle className="spin" size={15} /> {presentation.statusLabel}</p>
      )}
      {record && (
        <div className="approval-details">
          <div>
            <strong>{tr("Proposed simulation", "Vorgeschlagene Simulation")}</strong>
            <span>{approvalActionLabel(record.action.action_type)}</span>
            <span>{record.action.action_description}</span>
            {record.action.target_object && <span>{tr("Target", "Ziel")}: {record.action.target_object}</span>}
          </div>
          <div>
            <strong>{tr("Risk review", "Risikoprüfung")}</strong>
            <span>{riskLabel(record.risk_assessment.risk_level)}</span>
            <span>{record.risk_assessment.reason}</span>
            {record.risk_assessment.risk_flags.length > 0 && (
              <ul>{record.risk_assessment.risk_flags.map((flag) => <li key={flag}>{flag}</li>)}</ul>
            )}
          </div>
        </div>
      )}
      {approval?.decision === "skip" && approval.status === "pending" && (
        <p className="approval-skip-note">{tr("No decision was made. You can return to this approval later.", "Es wurde keine Entscheidung getroffen. Sie können später zu dieser Freigabe zurückkehren.")}</p>
      )}
      {error && <ErrorMessage message={error} />}
      {presentation.decisionOpen && (
        <div className="stacked-actions">
          <button disabled={status === "loading"} onClick={() => onDecision("approve")} type="button">{tr("Approve simulation", "Simulation freigeben")}</button>
          <button className="ghost" disabled={status === "loading"} onClick={() => onDecision("reject")} type="button">{tr("Reject", "Ablehnen")}</button>
          <button className="text-button" disabled={status === "loading"} onClick={() => onDecision("skip")} type="button">{tr("Skip for now", "Vorerst überspringen")}</button>
        </div>
      )}
      {presentation.recoveryAvailable && (
        <button className="approval-recovery-action" disabled={status === "loading"} onClick={() => onDecision("approve")} type="button">
          {tr("Complete simulation", "Simulation abschließen")}
        </button>
      )}
      {presentation.executionVisible && execution && (
        <div className={`simulation-result ${unsafeExecution ? "danger" : presentation.tone}`}>
          <strong aria-label={presentation.statusLabel}>{executionStatusLabel(execution.status)}</strong>
          <dl>
            <div><dt>{tr("Action", "Aktion")}</dt><dd>{approvalActionLabel(execution.action_type)}</dd></div>
            {execution.target_object && <div><dt>{tr("Target", "Ziel")}</dt><dd>{execution.target_object}</dd></div>}
            <div><dt>{tr("Result", "Ergebnis")}</dt><dd>{execution.message}</dd></div>
            <div><dt>{tr("Completed", "Abgeschlossen")}</dt><dd>{formatApprovalDate(execution.executed_at)}</dd></div>
            <div><dt>{tr("Simulation only", "Nur Simulation")}</dt><dd>{yesNo(execution.simulation_only)}</dd></div>
            <div><dt>{tr("Production execution", "Produktivausführung")}</dt><dd>{yesNo(execution.real_execution_performed || execution.business_action_executed || Boolean(approval?.production_executed))}</dd></div>
          </dl>
          <p className="simulation-safety-note">{tr("Simulation only · No production system was changed.", "Nur Simulation · Kein Produktivsystem wurde verändert.")}</p>
          {unsafeExecution && <p className="simulation-danger" role="alert">{tr("Unexpected execution flag received. Do not treat this result as simulation-safe.", "Unerwartetes Ausführungskennzeichen empfangen. Behandeln Sie dieses Ergebnis nicht als simulationssicher.")}</p>}
        </div>
      )}
    </section>
  );
}

function riskLabel(level: "low" | "medium" | "high"): string {
  return {
    low: tr("Low risk", "Niedriges Risiko"),
    medium: tr("Medium risk", "Mittleres Risiko"),
    high: tr("High risk", "Hohes Risiko"),
  }[level];
}

function executionStatusLabel(status: string): string {
  return status === "simulated_completed"
    ? tr("Simulation completed", "Simulation abgeschlossen")
    : tr("Simulation failed safely", "Simulation sicher fehlgeschlagen");
}

function formatApprovalDate(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString(localeTag());
}

function yesNo(value: boolean): string {
  return value ? tr("Yes", "Ja") : tr("No", "Nein");
}
