import { localeTag, tr } from "../locale";
import type { RunArtifact } from "../types/api";

export type ArtifactGroup =
  | "trace"
  | "summary"
  | "report"
  | "visualization"
  | "diagnostics"
  | "other";

export type ArtifactPresentation = {
  group: ArtifactGroup;
  title: string;
  description: string;
  typeLabel: string;
  downloadable: boolean;
};

export type ArtifactGroupPresentation = {
  group: ArtifactGroup;
  title: string;
  description: string;
  artifacts: Array<{
    artifact: RunArtifact;
    presentation: ArtifactPresentation;
  }>;
};

export type ArtifactSummary = {
  fileCount: number;
  totalSizeBytes: number;
  visualizationCount: number;
  traceCount: number;
};

const GROUP_ORDER: ArtifactGroup[] = [
  "trace",
  "summary",
  "report",
  "visualization",
  "diagnostics",
  "other",
];

export function presentArtifact(artifact: RunArtifact): ArtifactPresentation {
  if (artifact.kind === "trace_jsonl") {
    return presentation(
      "trace",
      tr("Detailed runtime events", "Detaillierte Laufzeitereignisse"),
      tr(
        "Machine-readable step-by-step trace in JSON Lines format.",
        "Maschinenlesbares schrittweises Protokoll im JSON-Lines-Format.",
      ),
      "JSONL",
    );
  }
  if (artifact.kind === "trace_csv") {
    return presentation(
      "trace",
      artifact.filename === "runtime_events.csv"
        ? tr("Runtime events for spreadsheet review", "Laufzeitereignisse zur Prüfung in Tabellenform")
        : tr("Runtime trace table", "Tabelle des Laufzeitprotokolls"),
      tr("The runtime trace in CSV format.", "Das Laufzeitprotokoll im CSV-Format."),
      "CSV",
    );
  }
  if (artifact.kind === "summary_csv") {
    return presentation(
      "summary",
      tr("Activity summary", "Aktivitätsübersicht"),
      tr(
        "Activity frequency and timing summary for this runtime.",
        "Zusammenfassung der Aktivitätshäufigkeiten und Laufzeiten.",
      ),
      "CSV",
    );
  }
  if (artifact.kind === "visualization_png") {
    const filename = artifact.filename.toLowerCase();
    const title = filename.includes("frequency")
      ? tr("Runtime flow by frequency", "Laufzeitfluss nach Häufigkeit")
      : filename.includes("performance")
        ? tr("Runtime flow by performance", "Laufzeitfluss nach Leistung")
        : filename.includes("variant")
          ? tr("Runtime variants", "Laufzeitvarianten")
          : tr("Runtime process visualization", "Visualisierung des Laufzeitprozesses");
    return presentation(
      "visualization",
      title,
      tr(
        "Process view generated from the runtime event log.",
        "Prozessansicht, die aus dem Laufzeitprotokoll erzeugt wurde.",
      ),
      "PNG",
    );
  }
  if (artifact.filename === "runtime_trace.html") {
    return presentation(
      "report",
      tr("Runtime trace report", "Bericht zum Laufzeitprotokoll"),
      tr(
        "Human-readable HTML report of the runtime path.",
        "Lesbarer HTML-Bericht zum Analyseablauf.",
      ),
      "HTML",
    );
  }
  if (artifact.filename === "runtime_trace.mmd") {
    return presentation(
      "report",
      tr("Mermaid diagram source", "Mermaid-Quelldatei"),
      tr(
        "Text source for the runtime trace diagram.",
        "Textquelle für das Diagramm des Laufzeitprotokolls.",
      ),
      "Mermaid",
    );
  }
  if (artifact.filename.toLowerCase().endsWith("diagnostics.txt")) {
    return presentation(
      "diagnostics",
      tr("Visualization diagnostics", "Diagnose der Visualisierung"),
      tr(
        "Technical notes produced when a visualization could not be generated normally.",
        "Technische Hinweise, wenn eine Visualisierung nicht regulär erstellt werden konnte.",
      ),
      "Text",
    );
  }
  return presentation(
    "other",
    artifact.filename,
    artifact.description || tr("Generated runtime file.", "Erzeugte Laufzeitdatei."),
    fallbackTypeLabel(artifact),
  );
}

export function groupArtifacts(artifacts: RunArtifact[]): ArtifactGroupPresentation[] {
  const groups = new Map<ArtifactGroup, ArtifactGroupPresentation>();
  for (const artifact of artifacts) {
    const item = { artifact, presentation: presentArtifact(artifact) };
    const group = groups.get(item.presentation.group) ?? groupPresentation(item.presentation.group);
    group.artifacts.push(item);
    groups.set(group.group, group);
  }
  return GROUP_ORDER.flatMap((group) => {
    const value = groups.get(group);
    if (!value) return [];
    value.artifacts.sort((left, right) =>
      left.artifact.relative_path.localeCompare(right.artifact.relative_path, "en"),
    );
    return [value];
  });
}

export function summarizeArtifacts(artifacts: RunArtifact[]): ArtifactSummary {
  return {
    fileCount: artifacts.length,
    totalSizeBytes: artifacts.reduce(
      (total, artifact) => total + (Number.isFinite(artifact.size_bytes) && artifact.size_bytes > 0 ? artifact.size_bytes : 0),
      0,
    ),
    visualizationCount: artifacts.filter((artifact) => artifact.kind === "visualization_png").length,
    traceCount: artifacts.filter((artifact) => artifact.kind === "trace_jsonl" || artifact.kind === "trace_csv").length,
  };
}

export function formatBytes(value: number): string {
  if (value === 0) return "0 B";
  if (!Number.isFinite(value) || value < 0) return tr("Not available", "Nicht verfügbar");
  const units = ["B", "KB", "MB", "GB"];
  const exponent = Math.min(Math.floor(Math.log(value) / Math.log(1024)), units.length - 1);
  const amount = value / 1024 ** exponent;
  return `${new Intl.NumberFormat(localeTag(), {
    maximumFractionDigits: exponent === 0 ? 0 : 1,
  }).format(amount)} ${units[exponent]}`;
}

export function formatArtifactDate(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? tr("Not available", "Nicht verfügbar")
    : date.toLocaleString(localeTag());
}

function presentation(
  group: ArtifactGroup,
  title: string,
  description: string,
  typeLabel: string,
): ArtifactPresentation {
  return { group, title, description, typeLabel, downloadable: true };
}

function groupPresentation(group: ArtifactGroup): ArtifactGroupPresentation {
  const copy: Record<ArtifactGroup, [string, string, string, string]> = {
    trace: [
      "Runtime trace",
      "Laufzeitprotokoll",
      "Step-by-step records of how Traceory processed this analysis.",
      "Schrittweise Aufzeichnungen darüber, wie Traceory diese Analyse verarbeitet hat.",
    ],
    summary: [
      "Runtime summary",
      "Laufzeitzusammenfassung",
      "Aggregated activity frequency and timing information.",
      "Zusammengefasste Häufigkeits- und Zeitinformationen der Aktivitäten.",
    ],
    report: [
      "Human-readable reports",
      "Lesbare Berichte",
      "Files for reviewing or sharing the runtime path.",
      "Dateien zur Prüfung oder Weitergabe des Analyseablaufs.",
    ],
    visualization: [
      "Runtime visualizations",
      "Laufzeitvisualisierungen",
      "Process views generated from the runtime event log.",
      "Prozessansichten, die aus dem Laufzeitprotokoll erzeugt wurden.",
    ],
    diagnostics: [
      "Diagnostics",
      "Diagnoseinformationen",
      "Technical notes produced when a visualization could not be generated normally.",
      "Technische Hinweise, wenn eine Visualisierung nicht regulär erstellt werden konnte.",
    ],
    other: [
      "Other generated files",
      "Weitere erzeugte Dateien",
      "Additional files generated while processing this analysis.",
      "Weitere Dateien, die bei der Verarbeitung dieser Analyse erzeugt wurden.",
    ],
  };
  const [title, titleDe, description, descriptionDe] = copy[group];
  return { group, title: tr(title, titleDe), description: tr(description, descriptionDe), artifacts: [] };
}

function fallbackTypeLabel(artifact: RunArtifact): string {
  const extension = artifact.filename.includes(".") ? artifact.filename.split(".").pop() : null;
  if (extension && extension.length <= 10) return extension.toUpperCase();
  const subtype = artifact.content_type.split("/").pop()?.replace(/^x-/, "");
  return subtype && subtype.length <= 16 ? subtype.toUpperCase() : tr("File", "Datei");
}
