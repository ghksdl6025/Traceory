import { tr } from "../locale";
import type { ToolProposalResponse } from "../types/api";

export type ToolProposalPresentationKind =
  | "unavailable"
  | "loading"
  | "proposed"
  | "not_reviewable"
  | "needs_revision"
  | "approved"
  | "rejected"
  | "registered";

export type ToolProposalPresentation = {
  kind: ToolProposalPresentationKind;
  tone: "neutral" | "progress" | "success" | "warning" | "danger";
  title: string;
  statusLabel: string;
  description: string;
  saveAllowed: boolean;
  rejectAllowed: boolean;
  skipAllowed: boolean;
  terminal: boolean;
  detailsVisible: boolean;
};

export function toolProposalValidationIsValid(response: ToolProposalResponse): boolean {
  return response.validation_status === "valid"
    && response.proposal?.validation_report?.is_valid !== false;
}

export function presentToolProposal(
  response: ToolProposalResponse | null,
  status: "idle" | "loading" | "loaded" | "error",
): ToolProposalPresentation {
  if (status === "loading") {
    return presentation(
      "loading",
      "progress",
      tr("Loading capability proposal", "Vorschlag für Analysefunktion wird geladen"),
    );
  }
  if (!response) {
    return presentation(
      "unavailable",
      "neutral",
      tr("Capability proposal unavailable", "Vorschlag für Analysefunktion nicht verfügbar"),
    );
  }

  const detailsVisible = Boolean(response.proposal);
  if (response.status === "proposed") {
    if (!toolProposalValidationIsValid(response)) {
      return presentation(
        "not_reviewable",
        "warning",
        tr("Proposal needs validation fixes", "Vorschlag muss vor der Speicherung geprüft werden"),
        tr(
          "This proposal cannot be saved for implementation until its validation issues are resolved.",
          "Dieser Vorschlag kann erst nach Behebung der Validierungsprobleme für die Umsetzung gespeichert werden.",
        ),
        false,
        true,
        true,
        false,
        detailsVisible,
      );
    }
    return presentation(
      "proposed",
      "warning",
      tr("Review analysis capability", "Analysefunktion prüfen"),
      tr(
        "This proposal describes a future read-only analysis capability. Saving it does not generate code, run a sandbox, register a tool, or rerun the current analysis.",
        "Dieser Vorschlag beschreibt eine zukünftige schreibgeschützte Analysefunktion. Durch das Speichern werden weder Code erzeugt, eine Sandbox gestartet, ein Tool registriert noch die aktuelle Analyse erneut ausgeführt.",
      ),
      true,
      true,
      true,
      false,
      detailsVisible,
    );
  }
  if (response.status === "needs_revision") {
    return presentation(
      "needs_revision",
      "warning",
      tr("Proposal needs revision", "Vorschlag muss überarbeitet werden"),
      tr(
        "Resolve the validation issues before saving this proposal for implementation.",
        "Beheben Sie die Validierungsprobleme, bevor Sie diesen Vorschlag für die Umsetzung speichern.",
      ),
      false,
      true,
      true,
      false,
      detailsVisible,
    );
  }
  if (response.status === "approved") {
    return presentation(
      "approved",
      "success",
      tr("Saved for future implementation", "Für spätere Umsetzung gespeichert"),
      tr(
        "This review records implementation intent only. No code was generated, no sandbox ran, and no tool was registered.",
        "Diese Prüfung speichert nur die Absicht zur späteren Umsetzung. Es wurde kein Code erzeugt, keine Sandbox ausgeführt und kein Tool registriert.",
      ),
      false,
      false,
      false,
      true,
      detailsVisible,
    );
  }
  if (response.status === "rejected") {
    return presentation(
      "rejected",
      "neutral",
      tr("Capability proposal rejected", "Vorschlag für Analysefunktion abgelehnt"),
      tr(
        "The proposal was not selected for future implementation.",
        "Der Vorschlag wurde nicht für eine spätere Umsetzung ausgewählt.",
      ),
      false,
      false,
      false,
      true,
      detailsVisible,
    );
  }
  return presentation(
    "registered",
    "success",
    tr("Analysis capability registered", "Analysefunktion registriert"),
    tr(
      "This is a historical registered proposal. Reviewing it here does not rerun the current analysis.",
      "Dies ist ein bereits registrierter Vorschlag. Die Anzeige startet die aktuelle Analyse nicht erneut.",
    ),
    false,
    false,
    false,
    true,
    detailsVisible,
  );
}

function presentation(
  kind: ToolProposalPresentationKind,
  tone: ToolProposalPresentation["tone"],
  title: string,
  description = "",
  saveAllowed = false,
  rejectAllowed = false,
  skipAllowed = false,
  terminal = false,
  detailsVisible = false,
): ToolProposalPresentation {
  return {
    kind,
    tone,
    title,
    statusLabel: title,
    description,
    saveAllowed,
    rejectAllowed,
    skipAllowed,
    terminal,
    detailsVisible,
  };
}
