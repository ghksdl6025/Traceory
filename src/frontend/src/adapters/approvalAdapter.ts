import { tr } from "../locale";
import type { ApprovalActionType, ApprovalResponse } from "../types/api";

export type ApprovalPresentationKind =
  | "unavailable"
  | "loading"
  | "pending"
  | "approved"
  | "approved_missing_execution"
  | "simulation_failed"
  | "rejected";

export type ApprovalPresentation = {
  kind: ApprovalPresentationKind;
  tone: "neutral" | "progress" | "success" | "warning" | "danger";
  title: string;
  statusLabel: string;
  description: string;
  decisionOpen: boolean;
  recoveryAvailable: boolean;
  executionVisible: boolean;
};

export function presentApproval(
  approval: ApprovalResponse | null,
  approvalStatus: "idle" | "loading" | "loaded" | "error",
): ApprovalPresentation {
  if (approvalStatus === "loading" && !approval) return presentation("loading", "progress", tr("Loading approval", "Freigabe wird geladen"));
  if (!approval) return presentation("unavailable", "neutral", tr("Approval unavailable", "Freigabe nicht verfügbar"));
  if (approval.status === "pending") {
    return presentation(
      "pending",
      "warning",
      tr("Approval needed", "Freigabe erforderlich"),
      tr("Review the proposed simulation. No production action will run.", "Prüfen Sie die vorgeschlagene Simulation. Es wird keine Produktivaktion ausgeführt."),
      true,
    );
  }
  if (approval.status === "rejected") {
    return presentation(
      "rejected",
      "neutral",
      tr("Simulation rejected", "Simulation abgelehnt"),
      tr("No simulation or production action was performed.", "Es wurde weder eine Simulation noch eine Produktivaktion ausgeführt."),
    );
  }
  const execution = approval.action_execution_result;
  if (!execution) {
    return presentation(
      "approved_missing_execution",
      "warning",
      tr("Approval recorded · simulation result missing", "Freigabe gespeichert · Simulationsergebnis fehlt"),
      tr("The approval was saved, but no simulation result is available yet.", "Die Freigabe wurde gespeichert, aber es liegt noch kein Simulationsergebnis vor."),
      false,
      true,
    );
  }
  const unsafe = !execution.simulation_only || execution.real_execution_performed || execution.business_action_executed || approval.production_executed;
  if (execution.status === "failed" || unsafe) {
    return presentation(
      "simulation_failed",
      "danger",
      unsafe ? tr("Unexpected execution flag received", "Unerwartetes Ausführungskennzeichen empfangen") : tr("Simulation failed safely", "Simulation sicher fehlgeschlagen"),
      unsafe ? tr("Do not treat this result as simulation-safe.", "Behandeln Sie dieses Ergebnis nicht als simulationssicher.") : tr("No production action was performed.", "Es wurde keine Produktivaktion ausgeführt."),
      false,
      false,
      true,
    );
  }
  return presentation(
    "approved",
    "success",
    tr("Simulation approved", "Simulation freigegeben"),
    tr("The simulation completed without changing any production system.", "Die Simulation wurde abgeschlossen, ohne ein Produktivsystem zu verändern."),
    false,
    false,
    true,
  );
}

export function approvalActionLabel(actionType: ApprovalActionType | string): string {
  const labels: Record<ApprovalActionType, [string, string]> = {
    create_follow_up_task: ["Create follow-up task", "Nachverfolgungsaufgabe erstellen"],
    notify_order_manager: ["Notify order manager", "Auftragsverantwortliche informieren"],
    notify_warehouse_team: ["Notify warehouse team", "Lagerteam informieren"],
    trigger_rpa_bot: ["Simulate RPA trigger", "RPA-Auslösung simulieren"],
    open_manual_review: ["Open manual review", "Manuelle Prüfung eröffnen"],
    no_action: ["No action", "Keine Aktion"],
  };
  const label = labels[actionType as ApprovalActionType];
  return label ? tr(...label) : actionType.replaceAll("_", " ");
}

function presentation(
  kind: ApprovalPresentationKind,
  tone: ApprovalPresentation["tone"],
  title: string,
  description = "",
  decisionOpen = false,
  recoveryAvailable = false,
  executionVisible = false,
): ApprovalPresentation {
  return { kind, tone, title, statusLabel: title, description, decisionOpen, recoveryAvailable, executionVisible };
}
