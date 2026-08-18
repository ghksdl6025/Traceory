import {
  ArrowUp,
  ChevronDown,
  Ellipsis,
  Globe2,
  LoaderCircle,
} from "lucide-react";
import { useEffect, useId, useRef, useState, type FocusEvent, type MouseEvent, type ReactNode } from "react";
import { formatSeconds } from "../adapters/profileAdapter";
import { compareVariants } from "../api/variants";
import { localeTag, tr, type AppLocale } from "../locale";
import type {
  CaseFilterOption,
  LogColumnMapping,
  LogInputDiagnosis,
  LogProfileResponse,
  LogUploadResponse,
  ProcessMapMetric,
  VariantComparisonResponse,
  VariantListResponse,
  VariantSummary,
} from "../types/api";
import { useWorkbench } from "./WorkbenchProvider";
import { type ScreenId } from "./workbenchTypes";

export function StatusPill({ label, status, tone }: { label: string; status: string; tone: "success" | "warning" | "danger" | "info" | "neutral" }) {
  return <span aria-label={`${label}: ${status}`} className={`status-pill ${tone}`} role="status" title={`${label}: ${status}`}>{label}<i /></span>;
}

export function HeaderLanguageMenu({ locale, onChange }: { locale: AppLocale; onChange: (locale: AppLocale) => void }) {
  const menuRef = useRef<HTMLDetailsElement>(null);
  const choose = (nextLocale: AppLocale) => {
    onChange(nextLocale);
    menuRef.current?.removeAttribute("open");
  };
  return (
    <details className="header-language-menu" ref={menuRef}>
      <summary aria-label={tr(`Language: ${locale.toUpperCase()}`, `Sprache: ${locale.toUpperCase()}`)} title={tr("Choose language", "Sprache wählen")}>
        <Globe2 aria-hidden="true" size={17} /><span aria-hidden="true" className={`language-flag flag-${locale}`} /><ChevronDown aria-hidden="true" size={15} />
      </summary>
      <div aria-label={tr("Choose language", "Sprache wählen")} role="group">
        <strong>{tr("Language", "Sprache")}</strong>
        <label><input className="sr-only" checked={locale === "en"} name="header-language" onChange={() => choose("en")} type="radio" /><span aria-hidden="true" className="language-flag flag-en" /><span>English</span></label>
        <label><input className="sr-only" checked={locale === "de"} name="header-language" onChange={() => choose("de")} type="radio" /><span aria-hidden="true" className="language-flag flag-de" /><span>Deutsch</span></label>
      </div>
    </details>
  );
}

export function PageIntro({ title, description }: { title: string; description: string }) {
  return (
    <div className="page-intro">
      <div>
        <p className="eyebrow">{tr("Workspace", "Arbeitsbereich")}</p>
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
    </div>
  );
}

export function OverviewTabs({ active, onChange }: { active: "map" | "statistics"; onChange: (screen: ScreenId) => void }) {
  return (
    <nav aria-label={tr("Overview sections", "Bereiche der Übersicht")} className="segmented overview-tabs">
      <button className={active === "map" ? "active" : ""} onClick={() => onChange("map")} type="button">{tr("Process", "Prozess")}</button>
      <button className={active === "statistics" ? "active" : ""} onClick={() => onChange("statistics")} type="button">{tr("Measures", "Kennzahlen")}</button>
    </nav>
  );
}

export function MoreNavigation({
  active,
  children,
  legacy,
  onLegacyChange,
}: {
  active: boolean;
  children: ReactNode;
  legacy: boolean;
  onLegacyChange: (enabled: boolean) => void;
}) {
  const detailsRef = useRef<HTMLDetailsElement | null>(null);
  useEffect(() => {
    const closeOutside = (event: PointerEvent) => {
      if (!detailsRef.current?.contains(event.target as Node)) detailsRef.current?.removeAttribute("open");
    };
    document.addEventListener("pointerdown", closeOutside);
    return () => document.removeEventListener("pointerdown", closeOutside);
  }, []);
  return (
    <details
      className="nav-more"
      onKeyDown={(event) => {
        if (event.key !== "Escape") return;
        event.stopPropagation();
        detailsRef.current?.removeAttribute("open");
        detailsRef.current?.querySelector("summary")?.focus();
      }}
      ref={detailsRef}
    >
      <summary aria-label={legacy ? tr("More", "Mehr") : tr("More tools", "Weitere Werkzeuge")} className={active ? "nav-item active" : "nav-item"}><Ellipsis aria-hidden="true" size={19} /><span>{legacy ? tr("More", "Mehr") : tr("More tools", "Weitere Werkzeuge")}</span></summary>
      <div className="nav-more-menu" onClick={() => detailsRef.current?.removeAttribute("open")}>
        {children}
        <button className="nav-more-rollback" onClick={() => onLegacyChange(!legacy)} type="button">
          {legacy ? tr("Use focused navigation", "Fokussierte Navigation verwenden") : tr("Restore classic navigation", "Klassische Navigation wiederherstellen")}
        </button>
      </div>
    </details>
  );
}

export function Step({ label, done }: { label: string; done: boolean }) {
  return <span className={done ? "step done" : "step"}>{label}</span>;
}

export function CaseFilterGroups({
  filters,
  selected,
  onSelect,
}: {
  filters: CaseFilterOption[];
  selected: string;
  onSelect: (key: string) => Promise<void>;
}) {
  const [tooltip, setTooltip] = useState<{ filter: CaseFilterOption; x: number; y: number } | null>(null);
  const [selectionError, setSelectionError] = useState("");
  const tooltipId = useId();
  const groups = filters.reduce<Record<string, CaseFilterOption[]>>((result, filter) => {
    (result[filter.group] ??= []).push(filter);
    return result;
  }, {});

  function showTooltip(event: MouseEvent<HTMLElement> | FocusEvent<HTMLElement>, filter: CaseFilterOption) {
    const rect = event.currentTarget.getBoundingClientRect();
    setTooltip({
      filter,
      x: Math.min(rect.right + 14, window.innerWidth - 380),
      y: Math.max(16, rect.top - 8),
    });
  }

  async function selectFilter(key: string) {
    setSelectionError("");
    try {
      await onSelect(key);
    } catch (error) {
      setSelectionError(error instanceof Error ? error.message : tr("Could not apply this filter.", "Dieser Filter konnte nicht angewendet werden."));
    }
  }

  return (
    <div className="case-filter-groups" onMouseLeave={() => setTooltip(null)}>
      {Object.entries(groups).map(([group, options]) => (
        <section key={group}>
          <h4>{group}</h4>
          <div className="case-filter-chips">
            {options.map((option) => (
              <button
                aria-describedby={tooltip?.filter.key === option.key ? tooltipId : undefined}
                aria-pressed={option.key === selected}
                className={option.key === selected ? "active" : "ghost"}
                disabled={option.case_count === 0}
                key={option.key}
                onClick={() => void selectFilter(option.key)}
                onMouseEnter={(event) => showTooltip(event, option)}
                onFocus={(event) => showTooltip(event, option)}
                onBlur={() => setTooltip(null)}
                onKeyDown={(event) => {
                  if (event.key === "Escape" && tooltip?.filter.key === option.key) {
                    event.preventDefault();
                    event.stopPropagation();
                    setTooltip(null);
                  }
                }}
                type="button"
              >
                {option.label} <span>{option.case_count}</span>
                <span aria-hidden="true" className="case-filter-help">
                  ?
                </span>
              </button>
            ))}
          </div>
        </section>
      ))}
      {selectionError && <p className="filter-validation" role="alert">{selectionError}</p>}
      {tooltip && (
        <div
          className="case-filter-tooltip"
          id={tooltipId}
          role="tooltip"
          style={{ left: tooltip.x, top: tooltip.y }}
        >
          <strong>{tooltip.filter.label}</strong>
          <span>{tooltip.filter.description}</span>
          {tooltip.filter.reference && <em>{tooltip.filter.reference}</em>}
        </div>
      )}
    </div>
  );
}

export function AgentQuestionBox() {
  const { askAgent, phase, activeLog, runRestoreStatus } = useWorkbench();
  const [text, setText] = useState("");
  const running = phase === "queued" || phase === "running" || phase === "cancelling" || runRestoreStatus === "loading";

  function submit() {
    const question = text.trim();
    if (!question || running || !activeLog) return;
    askAgent(question);
    setText("");
  }

  return (
    <form className="agent-composer" onSubmit={(event) => { event.preventDefault(); submit(); }}>
      <textarea
        aria-label={tr("Ask the process analyst", "Prozessanalysten fragen")}
        disabled={!activeLog}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            submit();
          }
        }}
        placeholder={tr("Ask about delays, repeated work, items, rules, or improvement opportunities...", "Fragen Sie nach Verzögerungen, wiederholter Arbeit, Vorgängen, Regeln oder Verbesserungsmöglichkeiten...")}
        rows={1}
        value={text}
      />
      <div className="composer-footer">
        <span>{activeLog ? tr("Uses this work file, active filters, and connected process documents", "Verwendet diese Arbeitsdatei, aktive Filter und verknüpfte Prozessdokumente") : tr("Choose a work file to begin", "Wählen Sie zum Start eine Arbeitsdatei")}</span>
        <button aria-label={tr("Send question", "Frage senden")} className="send-button" disabled={!activeLog || running || !text.trim()} title={tr("Send question", "Frage senden")} type="submit">
          {running ? <LoaderCircle className="spin" size={19} /> : <ArrowUp size={19} />}
        </button>
      </div>
    </form>
  );
}

export function MetricToggle({
  metric,
  active,
  onSelect,
}: {
  metric: ProcessMapMetric;
  active: ProcessMapMetric;
  onSelect: (metric: ProcessMapMetric) => void;
}) {
  return (
    <button
      aria-pressed={metric === active}
      className={metric === active ? "active" : "ghost"}
      onClick={() => onSelect(metric)}
      type="button"
    >
      {metric === "frequency" ? tr("Frequency", "Häufigkeit") : tr("Waiting time", "Wartezeit")}
    </button>
  );
}

export function Metric({ label, value, className = "" }: { label: string; value: string; className?: string }) {
  return <div className={`metric ${className}`}><span>{label}</span><strong>{value}</strong></div>;
}

export function LoadingMetric({ label }: { label: string }) {
  return (
    <div className="metric loading-metric">
      <span>{label}</span>
      <strong>{tr("Loading", "Wird geladen")}</strong>
    </div>
  );
}

export function LoadingPanel({ title, text }: { title: string; text: string }) {
  return (
    <div className="inline-loading-panel" role="status" aria-live="polite">
      <span className="loading-spinner small" aria-hidden="true" />
      <div>
        <strong>{title}</strong>
        <span>{text}</span>
      </div>
    </div>
  );
}

export function MapLoadingOverlay({ label }: { label: string }) {
  return (
    <div className="map-loading-overlay" role="status" aria-live="polite">
      <span className="loading-spinner" aria-hidden="true" />
      <strong>{label}</strong>
      <span>{tr("Calculating nodes, paths, and transition metrics.", "Knoten, Pfade und Übergangskennzahlen werden berechnet.")}</span>
    </div>
  );
}

export const emptyMapping: LogColumnMapping = {
  case_id_column: null,
  activity_column: null,
  timestamp_column: null,
  resource_column: null,
};

export function MappingSelect({
  columns,
  label,
  onChange,
  required = false,
  status,
  value,
}: {
  columns: string[];
  label: string;
  onChange: (value: string) => void;
  required?: boolean;
  status?: string;
  value: string | null;
}) {
  return (
    <label className="mapping-field">
      <span>{label}{required ? " *" : ""}</span>
      <select onChange={(event) => onChange(event.target.value)} value={value ?? ""}>
        <option value="">{tr("Select column", "Spalte auswählen")}</option>
        {columns.map((column) => (
          <option key={column} value={column}>{column}</option>
        ))}
      </select>
      {status && <small className="mapping-status">{status}</small>}
    </label>
  );
}

export function PreviewTable({ columns, rows }: { columns: string[]; rows: Array<Record<string, unknown>> }) {
  return (
    <section className="panel table-panel preview-panel">
      <div className="table-heading">
        <h3>{tr("File preview", "Dateivorschau")}</h3>
        <span className="muted">First {rows.length} rows</span>
      </div>
      <div className="preview-table-wrap">
        <table>
          <thead><tr>{columns.map((column) => <th key={column}>{column}</th>)}</tr></thead>
          <tbody>
            {rows.map((row, rowIndex) => (
              <tr key={rowIndex}>
                {columns.map((column) => (
                  <td key={`${rowIndex}-${column}`}>{String(row[column] ?? "")}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function Table({ title, columns, rows }: { title: string; columns: string[]; rows: string[][] }) {
  return (
    <section className="panel table-panel">
      {title && <h3>{title}</h3>}
      {rows.length ? (
        <table>
          <thead><tr>{columns.map((column) => <th key={column}>{column}</th>)}</tr></thead>
          <tbody>
            {rows.map((row, rowIndex) => (
              <tr key={rowIndex}>{row.map((cell, cellIndex) => <td key={`${rowIndex}-${cellIndex}`}>{cell}</td>)}</tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="muted">{tr("No data available.", "Keine Daten verfügbar.")}</p>
      )}
    </section>
  );
}

export function Collapsible({ title, children, open = false }: { title: string; children: ReactNode; open?: boolean }) {
  return (
    <details className="collapsible-panel" open={open}>
      <summary>{title}</summary>
      {children}
    </details>
  );
}

export function TransitionList({ rows }: { rows: string[][] }) {
  return (
    <section className="transition-list">
      <h3>{tr("Top transitions", "Häufigste Übergänge")}</h3>
      {rows.length ? rows.map(([from, to, count, avgWaiting]) => (
        <article className="transition-card" key={`${from}-${to}`}>
          <div className="transition-path">
            <span title={from}>{from}</span>
            <strong>{"\u2192"}</strong>
            <span title={to}>{to}</span>
          </div>
          <div className="transition-meta">
            <span>{count}</span>
            <span>{avgWaiting}</span>
          </div>
        </article>
      )) : <p className="muted">{tr("No transitions available.", "Keine Übergänge verfügbar.")}</p>}
    </section>
  );
}

export function VariantTable({ variants, limit = 5 }: { variants: VariantListResponse; limit?: number }) {
  const rows = variantsForCoverage(variants.variants, 80);
  const visibleRows = rows.slice(0, limit);
  const covered = rows.reduce((sum, row) => sum + row.percentage, 0);

  return (
    <section className="panel table-panel variants-panel">
      <div className="table-heading">
        <h3>Variants covering {Math.min(covered, 100).toFixed(1)}%</h3>
        <span className="muted">{visibleRows.length} of {variants.total_variants.toLocaleString()} variants shown</span>
      </div>
      <table className="variants-table">
        <thead><tr><th>ID</th><th>Sequence</th><th>Items</th><th>Share</th><th>Avg</th></tr></thead>
        <tbody>
          {visibleRows.map((variant) => (
            <tr key={variant.variant_id}>
              <td className="nowrap">{shortVariantId(variant.variant_id)}</td>
              <td><VariantSequence steps={variant.activity_sequence} /></td>
              <td className="numeric">{variant.case_count.toLocaleString()}</td>
              <td className="numeric">{variant.percentage.toFixed(1)}%</td>
              <td className="numeric">{formatVariantDuration(variant.average_duration_seconds)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

export function VariantComparisonPanel({
  logId,
  variants,
}: {
  logId: string | null;
  variants: VariantListResponse | null;
}) {
  const options = variants?.variants ?? [];
  const [left, setLeft] = useState("");
  const [right, setRight] = useState("");
  const [comparison, setComparison] = useState<VariantComparisonResponse | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setLeft(options[0]?.activity_sequence.join(" -> ") ?? "");
    setRight(options[1]?.activity_sequence.join(" -> ") ?? "");
    setComparison(null);
  }, [variants?.log_id, options.length]);

  async function runComparison() {
    if (!logId || !left || !right || left === right) return;
    setLoading(true);
    setError("");
    try {
      setComparison(await compareVariants(logId, left, right));
    } catch (nextError) {
      setError(nextError instanceof Error ? nextError.message : "Could not compare variants.");
    } finally {
      setLoading(false);
    }
  }

  if (options.length < 2) {
    return <p className="muted">At least two execution paths are required for comparison.</p>;
  }

  return (
    <div className="variant-comparison">
      <p className="muted">Select two common paths. The comparison uses complete items from the work file.</p>
      <div className="variant-compare-selectors">
        <label>Variant A<select value={left} onChange={(event) => setLeft(event.target.value)}>{options.map((item) => { const value = item.activity_sequence.join(" -> "); return <option key={item.variant_id} value={value}>{shortVariant(value)} ({item.case_count})</option>; })}</select></label>
        <label>Variant B<select value={right} onChange={(event) => setRight(event.target.value)}>{options.map((item) => { const value = item.activity_sequence.join(" -> "); return <option key={item.variant_id} value={value}>{shortVariant(value)} ({item.case_count})</option>; })}</select></label>
        <button className="primary-button" disabled={loading || left === right} onClick={() => void runComparison()} type="button">{loading ? "Comparing..." : "Compare"}</button>
      </div>
      {left === right && <p className="filter-validation">Choose two different variants.</p>}
      {error && <ErrorMessage message={error} />}
      {comparison && (
        <div className="variant-comparison-results">
          <VariantComparisonCard label="Variant A" side={comparison.left} unique={comparison.left_only_activities} />
          <VariantComparisonCard label="Variant B" side={comparison.right} unique={comparison.right_only_activities} />
          <div className="variant-difference-summary">
            <strong>Key differences</strong>
            <span>{comparison.common_activities.length} shared activities</span>
            <span>{comparison.left_only_transitions.length} transitions only in A</span>
            <span>{comparison.right_only_transitions.length} transitions only in B</span>
            <span>Average duration difference: {comparison.average_duration_difference_seconds == null ? "Not available" : formatSeconds(Math.abs(comparison.average_duration_difference_seconds))}</span>
          </div>
        </div>
      )}
    </div>
  );
}

export function VariantComparisonCard({
  label,
  side,
  unique,
}: {
  label: string;
  side: VariantComparisonResponse["left"];
  unique: string[];
}) {
  return (
    <article className="variant-comparison-card">
      <span>{label}</span>
      <strong>{side.case_count.toLocaleString()} items · {side.percentage.toFixed(1)}%</strong>
      <p>Average duration: {formatSeconds(side.average_duration_seconds)}</p>
      <div className="variant-path-preview">{side.activity_sequence.map((activity, index) => <span key={`${activity}-${index}`}>{activity}</span>)}</div>
      <p className="muted">Unique activities: {unique.length ? unique.join(", ") : "None"}</p>
    </article>
  );
}

export function VariantSequence({ steps }: { steps: string[] }) {
  const visible = steps.length > 6
    ? [...steps.slice(0, 3), `+${steps.length - 5} more`, ...steps.slice(-2)]
    : steps;
  return (
    <div className="variant-sequence">
      {visible.map((step, index) => (
        <span className={step.includes(" more") ? "variant-chip muted-chip" : "variant-chip"} key={`${step}-${index}`}>
          {step}
        </span>
      ))}
    </div>
  );
}

export function variantsForCoverage(variants: VariantSummary[], targetPercent: number): VariantSummary[] {
  let covered = 0;
  const rows: VariantSummary[] = [];
  for (const variant of variants) {
    if (covered >= targetPercent) break;
    rows.push(variant);
    covered += variant.percentage;
  }
  return rows;
}

export function shortVariantId(id: string): string {
  return id.replace(/^variant_?/, "V");
}

function shortVariant(value: string): string {
  return value.length > 62 ? `${value.slice(0, 59)}...` : value;
}

export function formatVariantDuration(seconds: number | null): string {
  if (seconds == null) return "-";
  if (seconds < 3600) return `${Math.round(seconds / 60)}m`;
  return `${(seconds / 3600).toFixed(1)}h`;
}

export function formatShortDateTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString(localeTag());
}

export function formatInteger(value: number): string {
  return value.toLocaleString(localeTag());
}

export function fourWordContext(log: LogUploadResponse): string {
  const summary = log.process_context?.summary?.replace(/^agent estimate:\s*/i, "").trim();
  if (!summary || !hasUsefulContext(log)) return tr("Context not inferred", "Kontext nicht erkannt");
  return summary.split(/\s+/).slice(0, 4).join(" ");
}

export function hasUsefulContext(log: LogUploadResponse): boolean {
  const summary = log.process_context?.summary?.toLowerCase().trim() ?? "";
  return Boolean(summary)
    && !summary.startsWith("this appears to be")
    && !summary.startsWith("process context has not")
    && summary !== "context not inferred";
}

export function ErrorMessage({ message, onRetry, title }: { message: string; onRetry?: () => void | Promise<void>; title?: string }) {
  return (
    <section className="panel error-panel" role="alert">
      <h3>{title ?? tr("Request failed", "Anfrage fehlgeschlagen")}</h3>
      <p>{message}</p>
      {onRetry && <button className="ghost" onClick={() => void onRetry()} type="button">{tr("Retry", "Erneut versuchen")}</button>}
    </section>
  );
}

export function readUiError(error: unknown): string {
  if (error instanceof Error) return error.message;
  return tr("Request failed.", "Anfrage fehlgeschlagen.");
}

export function inputTypeLabel(inputType: LogInputDiagnosis["input_type"]): string {
  const labels: Record<LogInputDiagnosis["input_type"], [string, string]> = {
    event_log: ["Work activity data", "Arbeitsablaufdaten"],
    milestone_table: ["Milestone table detected", "Meilensteintabelle erkannt"],
    snapshot_table: ["Current-state table detected", "Aktueller Status erkannt"],
    unknown: ["Structure needs review", "Struktur muss geprüft werden"],
  };
  return tr(...labels[inputType]);
}

export function defaultMilestoneName(column: string): string {
  return column
    .replace(/(?:_?(?:timestamp|datetime|date|time|at))$/i, "")
    .replace(/[_-]+/g, " ")
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .trim()
    .replace(/^./, (letter) => letter.toUpperCase()) || column;
}

export function roleForUploadColumn(
  column: string,
  log: LogUploadResponse,
  mapping: LogColumnMapping,
): string {
  if (column === mapping.case_id_column) return "Work item";
  if (column === mapping.activity_column) return "What happened";
  if (column === mapping.timestamp_column) return "When it happened";
  if (column === mapping.resource_column) return "Who handled it";
  if (column === log.detected_case_column) return "Work item";
  if (column === log.detected_activity_column) return "What happened";
  if (column === log.detected_timestamp_column) return "When it happened";
  if (column === log.detected_resource_column) return "Who handled it";
  return "Attribute";
}

export function delimiterLabel(delimiter?: string | null): string {
  if (delimiter === "\\t") return "Tab";
  if (delimiter === ";") return "Semicolon";
  if (delimiter === "|") return "Pipe";
  return delimiter === "," ? "Comma" : delimiter || tr("Unknown", "Unbekannt");
}

export function SourceProfileSummary({ profile }: { profile: LogProfileResponse["source_profile"] }) {
  if (!profile.fields.length) return null;
  return (
    <details className="source-profile-summary">
      <summary>{tr("Detected fields", "Erkannte Felder")} ({profile.fields.length})</summary>
      <ul>
        {profile.fields.map((field) => (
          <li key={field.name}>
            <strong>{field.name}</strong>
            <span>{field.data_type}</span>
            {field.roles.length > 0 && <small>{field.roles.join(", ")}</small>}
          </li>
        ))}
      </ul>
    </details>
  );
}
