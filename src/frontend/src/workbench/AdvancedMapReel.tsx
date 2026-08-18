import { ChevronDown, ChevronUp, GripHorizontal } from "lucide-react";
import type { KeyboardEventHandler, PointerEventHandler } from "react";
import { localeTag, tr } from "../locale";
import type { CaseSummary } from "../types/api";
import { AdvancedMapReelBody, type AdvancedMapReelBodyProps, type ReelView, type RouteRow } from "./AdvancedMapReelBody";

type ResizeControls = {
  collapsedHeight: number;
  minimumHeight: number;
  maximumHeight: number;
  currentHeight: number;
  collapsed: boolean;
  onKeyDown: KeyboardEventHandler<HTMLDivElement>;
  onPointerCancel: PointerEventHandler<HTMLDivElement>;
  onPointerDown: PointerEventHandler<HTMLDivElement>;
  onPointerMove: PointerEventHandler<HTMLDivElement>;
  onPointerUp: PointerEventHandler<HTMLDivElement>;
};

export function AdvancedMapReel({
  view,
  totalVariants,
  scopeCount,
  scopeLabel,
  itemCount,
  itemLabel,
  routeCount,
  routeCoverage,
  previewedItem,
  previewIsTransient,
  selectedRoute,
  selectedStatisticActivity,
  collapsed,
  resize,
  onTabKeyDown,
  onViewChange,
  onClearItem,
  onClearRoute,
  onClearStatistic,
  onToggleCollapsed,
  body,
}: {
  view: ReelView;
  totalVariants: number;
  scopeCount: number;
  scopeLabel: string;
  itemCount: number;
  itemLabel: string;
  routeCount: number;
  routeCoverage: number | null;
  previewedItem: CaseSummary | null;
  previewIsTransient: boolean;
  selectedRoute: RouteRow | null;
  selectedStatisticActivity: string | null;
  collapsed: boolean;
  resize: ResizeControls;
  onTabKeyDown: KeyboardEventHandler<HTMLElement>;
  onViewChange: (view: ReelView) => void;
  onClearItem: () => void;
  onClearRoute: () => void;
  onClearStatistic: () => void;
  onToggleCollapsed: () => void;
  body: AdvancedMapReelBodyProps;
}) {
  return (
    <section className="route-reel" aria-label={tr("Routes, replay, statistics, and items", "Routen, Wiedergabe, Kennzahlen und Vorgänge")}>
      <div
        aria-label={tr("Resize analysis panel", "Analysebereich vergrößern oder verkleinern")}
        aria-orientation="horizontal"
        aria-valuemax={resize.maximumHeight}
        aria-valuemin={resize.collapsedHeight}
        aria-valuenow={resize.collapsed ? resize.collapsedHeight : resize.currentHeight}
        aria-valuetext={resize.collapsed
          ? tr("Collapsed", "Geschlossen")
          : tr(`${resize.currentHeight} pixels high`, `${resize.currentHeight} Pixel hoch`)}
        className="route-reel-resize-handle"
        onKeyDown={resize.onKeyDown}
        onPointerCancel={resize.onPointerCancel}
        onPointerDown={resize.onPointerDown}
        onPointerMove={resize.onPointerMove}
        onPointerUp={resize.onPointerUp}
        role="separator"
        tabIndex={0}
        title={tr("Drag to resize. Use arrow keys when focused.", "Zum Ändern der Größe ziehen. Mit Pfeiltasten bedienen.")}
      >
        <GripHorizontal aria-hidden="true" />
      </div>
      <div className="route-reel-head">
        <nav aria-label={tr("Analysis views", "Analyseansichten")} className="route-reel-tabs" data-tour="advanced-reel" onKeyDown={onTabKeyDown} role="tablist">
          <ReelTab count={totalVariants} current={view} label={tr("Routes", "Routen")} onSelect={onViewChange} view="routes" />
          <ReelTab current={view} label={tr("Replay", "Wiedergabe")} onSelect={onViewChange} tour="advanced-replay" view="replay" />
          <ReelTab current={view} label={tr("Statistics", "Kennzahlen")} onSelect={onViewChange} view="statistics" />
          <ReelTab count={scopeCount} current={view} label={itemLabel} onSelect={onViewChange} view="items" />
        </nav>
        <div className="route-reel-head-meta">
          <ReelMeta
            itemCount={itemCount}
            onClearItem={onClearItem}
            onClearRoute={onClearRoute}
            onClearStatistic={onClearStatistic}
            previewedItem={previewedItem}
            previewIsTransient={previewIsTransient}
            routeCount={routeCount}
            routeCoverage={routeCoverage}
            scopeCount={scopeCount}
            scopeLabel={scopeLabel}
            selectedRoute={selectedRoute}
            selectedStatisticActivity={selectedStatisticActivity}
            view={view}
          />
          <button
            aria-expanded={!collapsed}
            aria-label={collapsed ? tr("Expand analysis panel", "Analysebereich öffnen") : tr("Collapse analysis panel", "Analysebereich schließen")}
            className="route-reel-collapse"
            onClick={onToggleCollapsed}
            title={collapsed ? tr("Expand analysis panel", "Analysebereich öffnen") : tr("Collapse analysis panel", "Analysebereich schließen")}
            type="button"
          >
            {collapsed ? <ChevronUp aria-hidden="true" /> : <ChevronDown aria-hidden="true" />}
          </button>
        </div>
      </div>
      <AdvancedMapReelBody {...body} />
    </section>
  );
}

function ReelTab({
  view,
  current,
  label,
  count,
  tour,
  onSelect,
}: {
  view: ReelView;
  current: ReelView;
  label: string;
  count?: number;
  tour?: string;
  onSelect: (view: ReelView) => void;
}) {
  return (
    <button
      aria-controls="route-reel-panel"
      aria-selected={current === view}
      className={current === view ? "active" : undefined}
      data-tour={tour}
      id={`route-reel-tab-${view}`}
      onClick={() => onSelect(view)}
      role="tab"
      tabIndex={current === view ? 0 : -1}
      type="button"
    >
      {label} {count != null && <span>{count}</span>}
    </button>
  );
}

function ReelMeta({
  view,
  scopeLabel,
  scopeCount,
  previewedItem,
  previewIsTransient,
  selectedRoute,
  selectedStatisticActivity,
  itemCount,
  routeCount,
  routeCoverage,
  onClearItem,
  onClearRoute,
  onClearStatistic,
}: {
  view: ReelView;
  scopeLabel: string;
  scopeCount: number;
  previewedItem: CaseSummary | null;
  previewIsTransient: boolean;
  selectedRoute: RouteRow | null;
  selectedStatisticActivity: string | null;
  itemCount: number;
  routeCount: number;
  routeCoverage: number | null;
  onClearItem: () => void;
  onClearRoute: () => void;
  onClearStatistic: () => void;
}) {
  return (
    <p>
      {view === "replay" ? (
        <span>{tr(
          `${scopeLabel} · ${scopeCount.toLocaleString(localeTag())} items · time windows`,
          `${scopeLabel} · ${scopeCount.toLocaleString(localeTag())} Vorgänge · Zeitfenster`,
        )}</span>
      ) : previewedItem ? (
        <>
          <span>{tr(`Item ${previewedItem.case_id} on map`, `Vorgang ${previewedItem.case_id} auf der Karte`)}</span>
          {!previewIsTransient && <ClearButton label={tr("Unpin", "Lösen")} onClick={onClearItem} />}
        </>
      ) : selectedRoute ? (
        <>
          <span>{tr(`Route ${selectedRoute.rank} on map`, `Route ${selectedRoute.rank} auf der Karte`)}</span>
          <ClearButton label={tr("Clear", "Aufheben")} onClick={onClearRoute} />
        </>
      ) : selectedStatisticActivity ? (
        <>
          <span>{tr(`${selectedStatisticActivity} on map`, `${selectedStatisticActivity} auf der Karte`)}</span>
          <ClearButton label={tr("Clear", "Aufheben")} onClick={onClearStatistic} />
        </>
      ) : view === "statistics" ? (
        <span>{tr(
          `${scopeCount.toLocaleString(localeTag())} items in the current scope`,
          `${scopeCount.toLocaleString(localeTag())} Vorgänge im aktuellen Umfang`,
        )}</span>
      ) : view === "items" ? (
        <span>{tr(
          `${itemCount.toLocaleString(localeTag())} items on this page · Hover or focus to trace`,
          `${itemCount.toLocaleString(localeTag())} Vorgänge auf dieser Seite · Zeigen oder fokussieren zum Verfolgen`,
        )}</span>
      ) : (
        <>
          {routeCount
            ? tr(`${routeCount} common routes`, `${routeCount} häufige Routen`)
            : tr("No routes available", "Keine Routen verfügbar")}
          {routeCoverage != null && <><span aria-hidden="true">·</span>{routeCoverage.toFixed(1)}%</>}
        </>
      )}
    </p>
  );
}

function ClearButton({ label, onClick }: { label: string; onClick: () => void }) {
  return <button className="route-reel-clear-selection" onClick={onClick} type="button">{label}</button>;
}
