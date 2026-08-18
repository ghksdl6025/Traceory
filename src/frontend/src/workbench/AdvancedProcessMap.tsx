import {
  Background,
  Controls,
  ReactFlow,
  type FitViewOptions,
  type ReactFlowInstance,
} from "@xyflow/react";
import type { KeyboardEventHandler, RefObject } from "react";
import type {
  ProcessMapDetail,
  WorkbenchFlowNode,
  WorkbenchMap,
} from "../adapters/processMapAdapter";
import { formatSeconds } from "../adapters/profileAdapter";
import { localeTag, tr } from "../locale";
import { edgeTypes, nodeTypes, ProcessMapViewportBridge } from "../features/process-map/ProcessMapGraph";
import type {
  CaseSummary,
  ProcessMapEdge,
  ProcessMapMetric,
  ProcessReplayFrame,
} from "../types/api";
import { ErrorMessage, formatShortDateTime, MapLoadingOverlay } from "./WorkbenchUi";
import type { ReelView, RouteRow } from "./AdvancedMapReelBody";

type AdvancedProcessMapProps = {
  view: ReelView;
  playing: boolean;
  replayFrame: ProcessReplayFrame | null;
  visibleReplayCounts: { moving: number; waiting: number };
  routeCoverage: number | null;
  previewedItem: CaseSummary | null;
  previewIsTransient: boolean;
  selectedRoute: RouteRow | null;
  selectedStatisticActivity: string | null;
  completeMap: boolean;
  visibleActivities: number;
  totalActivities: number;
  totalConnections: number;
  visibleRoutes: number;
  maxVariantPaths: number;
  totalVariants: number;
  error: string;
  onRetry: () => void;
  onKeyDown: KeyboardEventHandler<HTMLDivElement>;
  canvasRef: RefObject<HTMLDivElement | null>;
  loading: boolean;
  map: WorkbenchMap;
  graphKey: string;
  fitViewOptions: FitViewOptions;
  minZoom: number;
  onInit: (instance: ReactFlowInstance<WorkbenchFlowNode>) => void;
  scopeCount: number;
  processEdges: ProcessMapEdge[];
  metric: ProcessMapMetric;
  mapDetail: ProcessMapDetail;
};

export function AdvancedProcessMap({
  view,
  playing,
  replayFrame,
  visibleReplayCounts,
  routeCoverage,
  previewedItem,
  previewIsTransient,
  selectedRoute,
  selectedStatisticActivity,
  completeMap,
  visibleActivities,
  totalActivities,
  totalConnections,
  visibleRoutes,
  maxVariantPaths,
  totalVariants,
  error,
  onRetry,
  onKeyDown,
  canvasRef,
  loading,
  map,
  graphKey,
  fitViewOptions,
  minZoom,
  onInit,
  scopeCount,
  processEdges,
}: AdvancedProcessMapProps) {
  return (
    <section className="route-reel-map" data-tour="advanced-map" id="route-reel-map" aria-labelledby="route-reel-map-title">
      <h2 className="sr-only" id="route-reel-map-title">{tr("Process map", "Prozesskarte")}</h2>
      <MapStatus
        completeMap={completeMap}
        maxVariantPaths={maxVariantPaths}
        playing={playing}
        previewedItem={previewedItem}
        previewIsTransient={previewIsTransient}
        replayFrame={replayFrame}
        routeCoverage={routeCoverage}
        selectedRoute={selectedRoute}
        selectedStatisticActivity={selectedStatisticActivity}
        totalActivities={totalActivities}
        totalConnections={totalConnections}
        totalVariants={totalVariants}
        view={view}
        visibleActivities={visibleActivities}
        visibleReplayCounts={visibleReplayCounts}
        visibleRoutes={visibleRoutes}
      />
      {view === "replay" && <ReplayMapKey />}
      {error && <ErrorMessage message={error} onRetry={onRetry} />}
      <div
        aria-keyshortcuts="+ - 0"
        aria-label={tr("Process map. The view adjusts automatically. Use plus and minus to zoom, and zero to reset the view.", "Prozesskarte. Die Ansicht passt sich automatisch an. Mit Plus und Minus zoomen, mit Null die Ansicht zurücksetzen.")}
        className="map-canvas route-reel-canvas"
        onKeyDown={onKeyDown}
        ref={canvasRef}
        tabIndex={0}
      >
        {loading && <MapLoadingOverlay label={tr("Building process map…", "Prozesskarte wird erstellt…")} />}
        {map.nodes.length ? (
          <ReactFlow
            edges={map.flowEdges}
            key={graphKey}
            fitView
            fitViewOptions={fitViewOptions}
            minZoom={minZoom}
            nodes={map.nodes}
            nodesConnectable={false}
            nodesDraggable={false}
            onInit={onInit}
            edgeTypes={edgeTypes}
            nodeTypes={nodeTypes}
            proOptions={{ hideAttribution: true }}
          >
            <ProcessMapViewportBridge />
            <Background color="#d7dde6" gap={18} size={1} />
            <Controls fitViewOptions={fitViewOptions} showInteractive={false} />
          </ReactFlow>
        ) : !loading && (
          <p className="empty-state">{tr("No process map data available.", "Keine Prozesskartendaten verfügbar.")}</p>
        )}
      </div>
      <MapTextAlternative
        map={map}
        previewedItem={previewedItem}
        processEdges={processEdges}
        replayFrame={view === "replay" ? replayFrame : null}
        scopeCount={scopeCount}
        selectedRoute={selectedRoute}
      />
      {map.warnings.length > 0 && (
        <details className="route-reel-warnings">
          <summary>{tr(`${map.warnings.length} map warnings`, `${map.warnings.length} Hinweise zur Karte`)}</summary>
          <ul>{map.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>
        </details>
      )}
    </section>
  );
}

function MapStatus(props: Pick<AdvancedProcessMapProps,
  "view" | "playing" | "replayFrame" | "visibleReplayCounts" | "routeCoverage" | "previewedItem"
  | "previewIsTransient" | "selectedRoute" | "selectedStatisticActivity" | "completeMap" | "visibleActivities"
  | "totalActivities" | "totalConnections" | "visibleRoutes" | "maxVariantPaths" | "totalVariants"
>) {
  return (
    <div aria-atomic="true" aria-live={props.view === "replay" ? "off" : "polite"} className="route-reel-map-status" role="status">
      {props.view === "replay" ? (
        <>
          <strong>{tr("Current scope replay", "Wiedergabe des aktuellen Umfangs")}</strong>
          <span aria-hidden="true">·</span>
          <span>
            {props.playing ? tr("Playing time windows", "Zeitfenster laufen") : tr("Paused", "Pausiert")}
            {props.replayFrame && tr(
              ` · map ${props.visibleReplayCounts.moving}/${props.replayFrame.moving_count} moved, ${props.visibleReplayCounts.waiting}/${props.replayFrame.waiting_count} waiting`,
              ` · Karte ${props.visibleReplayCounts.moving}/${props.replayFrame.moving_count} bewegt, ${props.visibleReplayCounts.waiting}/${props.replayFrame.waiting_count} wartend`,
            )}
            {props.routeCoverage != null && tr(` · ${props.routeCoverage.toFixed(1)}% routes`, ` · ${props.routeCoverage.toFixed(1)}% Routen`)}
          </span>
        </>
      ) : props.previewedItem ? (
        <>
          <strong>{tr(`Item ${props.previewedItem.case_id} highlighted`, `Vorgang ${props.previewedItem.case_id} hervorgehoben`)}</strong>
          <span aria-hidden="true">·</span>
          <span>{props.previewIsTransient
            ? tr("Preview only; scope unchanged", "Nur Vorschau; Umfang unverändert")
            : tr("Evidence only; scope unchanged", "Nur Beleg; Umfang unverändert")}</span>
        </>
      ) : props.selectedRoute ? (
        <>
          <strong>{tr(`Route ${props.selectedRoute.rank} highlighted`, `Route ${props.selectedRoute.rank} hervorgehoben`)}</strong>
          <span aria-hidden="true">·</span>
          <span>{tr("Evidence only; scope unchanged", "Nur Beleg; Umfang unverändert")}</span>
        </>
      ) : props.selectedStatisticActivity ? (
        <>
          <strong>{tr(`${props.selectedStatisticActivity} highlighted`, `${props.selectedStatisticActivity} hervorgehoben`)}</strong>
          <span aria-hidden="true">·</span>
          <span>{tr("Evidence only; scope unchanged", "Nur Beleg; Umfang unverändert")}</span>
        </>
      ) : (
        <>
          <strong>{props.completeMap ? tr("Complete map", "Vollständige Karte") : tr("Readable map", "Lesbare Karte")}</strong>
          <span aria-hidden="true">·</span>
          {props.visibleActivities.toLocaleString(localeTag())} / {props.totalActivities.toLocaleString(localeTag())} {tr("steps", "Schritte")}
          <span aria-hidden="true">·</span>
          {props.completeMap
            ? tr(`${props.totalConnections} observed connections`, `${props.totalConnections} beobachtete Verbindungen`)
            : props.routeCoverage == null
              ? tr(`top ${Math.min(props.visibleRoutes, props.maxVariantPaths)} routes`, `Top ${Math.min(props.visibleRoutes, props.maxVariantPaths)} Routen`)
              : tr(`${Math.min(props.visibleRoutes, props.maxVariantPaths)} common routes shown · ${props.routeCoverage.toFixed(1)}% of items`, `${Math.min(props.visibleRoutes, props.maxVariantPaths)} häufige Routen gezeigt · ${props.routeCoverage.toFixed(1)}% der Vorgänge`)}
        </>
      )}
    </div>
  );
}

function ReplayMapKey() {
  return (
    <div
      aria-label={tr(
        "Map key. Blue dots are a moving sample. Amber clusters are exact waiting totals. Amber lines mean longer time between steps.",
        "Kartenlegende. Blaue Punkte sind eine Bewegungsstichprobe. Orange Gruppen zeigen exakte Wartezahlen. Orange Linien bedeuten längere Zeit zwischen Schritten.",
      )}
      className="process-replay-map-key"
      role="note"
    >
      <span><i aria-hidden="true" className="is-flow" />{tr("Moving sample", "Bewegungsstichprobe")}</span>
      <span><i aria-hidden="true" className="is-queue" />{tr("Waiting items", "Wartende Vorgänge")}</span>
      <span><i aria-hidden="true" className="is-delay" />{tr("Longer time", "Längere Zeit")}</span>
    </div>
  );
}

function MapTextAlternative({
  map,
  replayFrame,
  scopeCount,
  processEdges,
  previewedItem,
  selectedRoute,
}: {
  map: WorkbenchMap;
  replayFrame: ProcessReplayFrame | null;
  scopeCount: number;
  processEdges: ProcessMapEdge[];
  previewedItem: CaseSummary | null;
  selectedRoute: RouteRow | null;
}) {
  if (replayFrame) {
    return (
      <table className="sr-only">
        <caption>{tr(
          `Current replay window for all ${scopeCount.toLocaleString(localeTag())} filtered items, starting ${formatShortDateTime(replayFrame.timestamp)}. The visual map shows common routes; this table includes every active transition in the filtered scope.`,
          `Aktuelles Wiedergabefenster für alle ${scopeCount.toLocaleString(localeTag())} gefilterten Vorgänge, beginnend ${formatShortDateTime(replayFrame.timestamp)}. Die visuelle Karte zeigt häufige Routen; diese Tabelle enthält jeden aktiven Übergang im gefilterten Umfang.`,
        )}</caption>
        <thead><tr><th>{tr("From", "Von")}</th><th>{tr("To", "Nach")}</th><th>{tr("Moved in window", "Im Fenster bewegt")}</th><th>{tr("Waiting in window", "Im Fenster wartend")}</th><th>{tr("Average time between", "Durchschnittliche Zwischenzeit")}</th></tr></thead>
        <tbody>{replayFrame.edges.map((edge) => (
          <tr key={`${edge.source}-${edge.target}`}>
            <td>{edge.source}</td><td>{edge.target}</td><td>{edge.moving_count}</td><td>{edge.waiting_count}</td>
            <td>{formatSeconds(processEdges.find((candidate) => candidate.source === edge.source && candidate.target === edge.target)?.avg_waiting_seconds ?? null)}</td>
          </tr>
        ))}</tbody>
      </table>
    );
  }
  return (
    <table className="sr-only">
      <caption>{previewedItem
        ? tr(`Process map connections. Item ${previewedItem.case_id} is previewed without changing the filter scope.`, `Verbindungen der Prozesskarte. Vorgang ${previewedItem.case_id} wird als Vorschau angezeigt, ohne den Filterumfang zu ändern.`)
        : selectedRoute
          ? tr(`Process map connections. Route ${selectedRoute.rank} is highlighted without changing the filter scope.`, `Verbindungen der Prozesskarte. Route ${selectedRoute.rank} ist hervorgehoben, ohne den Filterumfang zu ändern.`)
          : tr("Process map connections", "Verbindungen der Prozesskarte")}</caption>
      <thead><tr><th>{tr("From", "Von")}</th><th>{tr("To", "Nach")}</th><th>{tr("Items", "Vorgänge")}</th><th>{tr("Average wait", "Durchschnittliche Wartezeit")}</th></tr></thead>
      <tbody>{map.edges.map(([from, to, count, waiting]) => <tr key={`${from}-${to}`}><td>{from}</td><td>{to}</td><td>{count}</td><td>{waiting}</td></tr>)}</tbody>
    </table>
  );
}
