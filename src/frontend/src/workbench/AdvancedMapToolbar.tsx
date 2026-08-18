import { ListFilter, Maximize2, Minimize2, RotateCcw, Search, SlidersHorizontal } from "lucide-react";
import type { RefObject } from "react";
import type { ProcessMapDetail } from "../adapters/processMapAdapter";
import type { WorkbenchProfile } from "../adapters/profileAdapter";
import { formatSeconds } from "../adapters/profileAdapter";
import { localeTag, tr } from "../locale";
import type { LogUploadResponse, ProcessMapMetric } from "../types/api";
import { LoadingPanel, MetricToggle } from "./WorkbenchUi";
import type { StoryDestinationContext } from "./workbenchTypes";

type FilterControls = {
  open: boolean;
  activeCount: number;
  undoCount: number;
  busy: boolean;
  buttonRef: RefObject<HTMLButtonElement | null>;
  onToggle: (trigger: HTMLButtonElement) => void;
  onUndo: () => void;
};

type ActivitySearchControls = {
  open: boolean;
  buttonRef: RefObject<HTMLButtonElement | null>;
  onToggle: () => void;
};

type ScopeSummary = {
  label: string;
  count: number;
  total: number;
  activeFilterCount: number;
  affectedCount: number | null;
  onOpen: () => void;
};

type ProcessContextControls = {
  log: LogUploadResponse | null;
  profile: WorkbenchProfile | null;
  loading: boolean;
  draft: string;
  editing: boolean;
  error: string;
  onInfer: () => void;
  onToggleEditing: () => void;
  onDraftChange: (draft: string) => void;
  onSave: () => void;
};

type MapControls = {
  metric: ProcessMapMetric;
  detail: ProcessMapDetail;
  complete: boolean;
  visibleRoutes: number;
  maxRoutes: number;
  fullscreen: boolean;
  fullscreenEnabled: boolean;
  onMetricChange: (metric: ProcessMapMetric) => void;
  onDetailChange: (detail: ProcessMapDetail) => void;
  onVisibleRoutesChange: (routes: number) => void;
  onToggleFullscreen: () => void;
};

export function AdvancedMapToolbar({
  filters,
  activitySearch,
  scope,
  processContext,
  storyContext,
  map,
}: {
  filters: FilterControls;
  activitySearch: ActivitySearchControls;
  scope: ScopeSummary;
  processContext: ProcessContextControls;
  storyContext?: StoryDestinationContext;
  map: MapControls;
}) {
  return (
    <div className="route-reel-toolbar" aria-label={tr("Process map controls", "Steuerung der Prozesskarte")}>
      <button
        aria-controls="route-reel-filters"
        aria-expanded={filters.open}
        aria-keyshortcuts="F"
        className="route-reel-filter-trigger"
        onClick={(event) => filters.onToggle(event.currentTarget)}
        ref={filters.buttonRef}
        type="button"
      >
        <ListFilter aria-hidden="true" />
        <span>{tr("Filters", "Filter")}</span>
        {filters.activeCount > 0 && <strong>{filters.activeCount}</strong>}
        <kbd>F</kbd>
      </button>
      <button
        aria-keyshortcuts="Control+Z"
        aria-label={tr("Undo last filter", "Letzten Filter rückgängig machen")}
        className="route-reel-icon-action"
        disabled={!filters.undoCount || filters.busy}
        onClick={filters.onUndo}
        title={tr("Undo last filter (Ctrl+Z)", "Letzten Filter rückgängig machen (Strg+Z)")}
        type="button"
      >
        <RotateCcw aria-hidden="true" />
      </button>
      <button
        aria-controls="route-reel-activity-search"
        aria-expanded={activitySearch.open}
        aria-keyshortcuts="/"
        aria-label={tr("Find a step", "Schritt suchen")}
        className="route-reel-icon-action"
        onClick={activitySearch.onToggle}
        ref={activitySearch.buttonRef}
        title={tr("Find a step (/)", "Schritt suchen (/)")}
        type="button"
      >
        <Search aria-hidden="true" />
      </button>
      <button
        aria-label={scope.affectedCount == null
          ? undefined
          : tr(`Compare ${scope.count.toLocaleString(localeTag())} items; open ${scope.affectedCount.toLocaleString(localeTag())} affected items`, `${scope.count.toLocaleString(localeTag())} Vorgänge vergleichen; ${scope.affectedCount.toLocaleString(localeTag())} betroffene Vorgänge öffnen`)}
        className="route-reel-scope"
        data-tour="advanced-scope"
        onClick={scope.onOpen}
        type="button"
      >
        <span title={scope.label}>{scope.affectedCount == null ? scope.label : tr("Finding highlighted", "Befund hervorgehoben")}</span>
        <strong>
          {scope.affectedCount == null ? (
            <>
              {scope.count.toLocaleString(localeTag())} / {scope.total.toLocaleString(localeTag())} {tr("items", "Vorgänge")}
              {scope.activeFilterCount > 0 && scope.count === scope.total ? <small>{tr("all match", "alle passen")}</small> : null}
            </>
          ) : tr(
            `${scope.count.toLocaleString(localeTag())} compared · ${scope.affectedCount.toLocaleString(localeTag())} affected`,
            `${scope.count.toLocaleString(localeTag())} verglichen · ${scope.affectedCount.toLocaleString(localeTag())} betroffen`,
          )}
        </strong>
      </button>
      <div className="route-reel-toolbar-spacer" />
      <ProcessSummary controls={processContext} />
      {storyContext?.analysis && <SelectedEvidence analysis={storyContext.analysis} />}
      <div className="segmented route-reel-metric" data-tour="advanced-metric">
        <MetricToggle metric="frequency" active={map.metric} onSelect={map.onMetricChange} />
        <MetricToggle metric="performance" active={map.metric} onSelect={map.onMetricChange} />
      </div>
      <div className="route-reel-map-controls">
        <MapControlFields map={map} />
      </div>
      <details className="route-reel-map-options">
        <summary><SlidersHorizontal aria-hidden="true" />{tr("Map options", "Kartenoptionen")}</summary>
        <div className="route-reel-map-options-panel"><MapControlFields map={map} /></div>
      </details>
    </div>
  );
}

function MapControlFields({ map }: { map: MapControls }) {
  return (
    <>
      <label className="route-reel-map-detail">
        <span>{tr("Map", "Karte")}</span>
        <select
          aria-label={tr("Map detail", "Kartendetail")}
          onChange={(event) => map.onDetailChange(event.target.value as ProcessMapDetail)}
          title={tr("Readable shows common routes. Complete shows every observed connection.", "Lesbar zeigt häufige Routen. Vollständig zeigt jede beobachtete Verbindung.")}
          value={map.detail}
        >
          <option value="readable">{tr("Readable · common routes", "Lesbar · häufige Routen")}</option>
          <option value="complete">{tr("Complete · all connections", "Vollständig · alle Verbindungen")}</option>
        </select>
      </label>
      {!map.complete && (
        <label className="inline-slider route-reel-detail">
          {tr("Routes", "Routen")} <strong>{Math.min(map.visibleRoutes, map.maxRoutes)}</strong>
          <input
            max={map.maxRoutes}
            min={1}
            onChange={(event) => map.onVisibleRoutesChange(Number(event.target.value))}
            type="range"
            value={Math.min(map.visibleRoutes, map.maxRoutes)}
          />
        </label>
      )}
      <button
        aria-label={map.fullscreen ? tr("Exit full screen", "Vollbild beenden") : tr("Open full screen", "Vollbild öffnen")}
        className="route-reel-icon-action"
        disabled={!map.fullscreenEnabled}
        onClick={map.onToggleFullscreen}
        title={map.fullscreen ? tr("Exit full screen", "Vollbild beenden") : tr("Open full screen", "Vollbild öffnen")}
        type="button"
      >
        {map.fullscreen ? <Minimize2 aria-hidden="true" /> : <Maximize2 aria-hidden="true" />}
      </button>
    </>
  );
}

function ProcessSummary({ controls }: { controls: ProcessContextControls }) {
  if (!controls.log) return null;
  return (
    <details className="route-reel-disclosure route-reel-process-summary">
      <summary>{tr("Process summary", "Prozessübersicht")}</summary>
      <section className="process-context-card">
        <div className="process-context-heading">
          <h3>{tr("What this work file shows", "Was diese Arbeitsdatei zeigt")}</h3>
          <div className="button-row">
            <button className="ghost" disabled={controls.loading} onClick={controls.onInfer} type="button">
              {controls.loading ? tr("Asking AI…", "KI wird gefragt…") : tr("Ask AI", "KI fragen")}
            </button>
            <button className="ghost" onClick={controls.onToggleEditing} type="button">
              {controls.editing ? tr("Close editor", "Editor schließen") : tr("Edit", "Bearbeiten")}
            </button>
          </div>
        </div>
        {controls.editing ? (
          <>
            <textarea aria-label={tr("Process context", "Prozesskontext")} onChange={(event) => controls.onDraftChange(event.target.value)} value={controls.draft} />
            <button disabled={controls.loading} onClick={controls.onSave} type="button">
              {controls.loading ? tr("Saving…", "Wird gespeichert…") : tr("Save context", "Kontext speichern")}
            </button>
          </>
        ) : controls.loading ? (
          <LoadingPanel title={tr("Asking AI…", "KI wird gefragt…")} text={tr("Checking step names and file details.", "Schrittnamen und Dateidetails werden geprüft.")} />
        ) : (
          <p className="process-context-summary">
            {controls.log.process_context?.summary
              ?? (controls.profile
                ? tr(
                    `We found ${controls.profile.activityCount} steps across ${controls.profile.caseCount} items. AI can add a plain-language description.`,
                    `Wir haben ${controls.profile.activityCount} Aktivitäten in ${controls.profile.caseCount} Vorgängen gefunden. Die KI kann eine verständliche Beschreibung ergänzen.`,
                  )
                : tr("The process summary will appear after the work file is ready.", "Die Prozessübersicht erscheint, sobald die Arbeitsdatei bereit ist."))}
          </p>
        )}
        {controls.error && <span className="error-text">{controls.error}</span>}
      </section>
    </details>
  );
}

function SelectedEvidence({ analysis }: { analysis: NonNullable<StoryDestinationContext["analysis"]> }) {
  return (
    <details className="route-reel-disclosure route-reel-evidence-disclosure">
      <summary>{tr("Selected evidence", "Ausgewählte Belege")}</summary>
      <section className="panel finding-analysis" aria-labelledby="finding-analysis-title">
        <h3 id="finding-analysis-title">{tr("Evidence behind this wait", "Belege für diese Wartezeit")}</h3>
        <div className="finding-analysis-metrics">
          <div><span>{tr("Median", "Median")}</span><strong>{formatSeconds(analysis.typicalMedianWaitingSeconds)}</strong></div>
          <div><span>p90</span><strong>{formatSeconds(analysis.p90WaitingSeconds)}</strong></div>
          <div><span>{tr("Review threshold", "Prüfschwelle")}</span><strong>{formatSeconds(analysis.reviewThresholdSeconds)}</strong></div>
          <div><span>{tr("Comparable / excluded", "Vergleichbar / ausgeschlossen")}</span><strong>{analysis.sampleCount.toLocaleString(localeTag())} / {analysis.excludedCount.toLocaleString(localeTag())}</strong></div>
        </div>
        <div className="finding-analysis-grid">
          <div>
            <h4>{tr("Waiting-time trend", "Trend der Wartezeit")}</h4>
            {analysis.trend.length ? (
              <table>
                <thead><tr><th>{tr("Period", "Zeitraum")}</th><th>{tr("Median", "Median")}</th><th>{tr("Flagged", "Markiert")}</th><th>n</th></tr></thead>
                <tbody>{analysis.trend.slice(-12).map((point) => <tr key={point.period}><td>{point.period}</td><td>{formatSeconds(point.median_waiting_seconds)}</td><td>{point.flagged_count.toLocaleString(localeTag())}</td><td>{point.sample_count.toLocaleString(localeTag())}</td></tr>)}</tbody>
              </table>
            ) : <p className="muted">{tr("No dated trend is available.", "Kein datierter Trend verfügbar.")}</p>}
          </div>
          <div>
            <h4>{tr("Most common routes", "Häufigste Routen")}</h4>
            <p><b>{tr("Typical", "Typisch")}:</b> {analysis.typicalTopRoute.join(" → ") || "—"}</p>
            <p><b>{tr("Flagged", "Markiert")}:</b> {analysis.flaggedTopRoute.join(" → ") || "—"}</p>
            {analysis.segmentUnavailableReason && <p className="muted"><b>{tr("Segment comparison unavailable", "Segmentvergleich nicht verfügbar")}:</b> {analysis.segmentUnavailableReason}</p>}
          </div>
        </div>
      </section>
    </details>
  );
}
