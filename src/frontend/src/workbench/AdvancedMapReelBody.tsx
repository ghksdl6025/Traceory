import type { RefObject } from "react";
import type { WorkbenchProfile } from "../adapters/profileAdapter";
import { formatSeconds } from "../adapters/profileAdapter";
import { localeTag, tr } from "../locale";
import { ProcessReplayControls } from "../features/process-replay/ProcessReplayControls";
import type { CaseSummary, ProcessReplayResponse } from "../types/api";
import { shortVariant } from "./CaseFilters";
import { ErrorMessage } from "./WorkbenchUi";

export type ReelView = "routes" | "replay" | "statistics" | "items";

export type RouteRow = {
  id: string;
  rank: number;
  activities: string[];
  sequence: string;
  items: string;
  share: string;
  duration: string;
};

type ReplayModel = {
  replay: ProcessReplayResponse | null;
  status: "idle" | "loading" | "loaded" | "error";
  error: string;
  frameIndex: number;
  playing: boolean;
  speed: number;
  visibleMovingCount: number;
  visibleWaitingCount: number;
  visibleRouteCoverage: number | null;
  onFrameChange: (index: number) => void;
  onPlayingChange: (playing: boolean) => void;
  onRetry: () => void;
  onSpeedChange: (speed: number) => void;
};

export type AdvancedMapReelBodyProps = {
  view: ReelView;
  bodyRef: RefObject<HTMLDivElement | null>;
  replay: ReplayModel;
  profile: WorkbenchProfile | null;
  selectedStatisticActivity: string | null;
  onSelectStatisticActivity: (activity: string, trigger: HTMLButtonElement) => void;
  casesStatus: "idle" | "loading" | "loaded" | "error";
  casesError: string;
  items: CaseSummary[];
  previewedItemId: string | null;
  selectedItemId: string | null;
  onPreviewItem: (itemId: string | null) => void;
  onFocusItem: (itemId: string | null) => void;
  onSelectItem: (itemId: string, trigger: HTMLButtonElement) => void;
  routes: RouteRow[];
  selectedRouteId: string | null;
  onSelectRoute: (routeId: string, trigger: HTMLButtonElement) => void;
};

export function AdvancedMapReelBody({
  view,
  bodyRef,
  replay,
  profile,
  selectedStatisticActivity,
  onSelectStatisticActivity,
  casesStatus,
  casesError,
  items,
  previewedItemId,
  selectedItemId,
  onPreviewItem,
  onFocusItem,
  onSelectItem,
  routes,
  selectedRouteId,
  onSelectRoute,
}: AdvancedMapReelBodyProps) {
  return (
    <div aria-labelledby={`route-reel-tab-${view}`} className="route-reel-table-wrap" id="route-reel-panel" ref={bodyRef} role="tabpanel">
      {view === "replay" ? (
        <ProcessReplayControls
          error={replay.error}
          frameIndex={replay.frameIndex}
          loading={replay.status === "loading"}
          onFrameChange={replay.onFrameChange}
          onPlayingChange={replay.onPlayingChange}
          onRetry={replay.onRetry}
          onSpeedChange={replay.onSpeedChange}
          playing={replay.playing}
          replay={replay.replay}
          speed={replay.speed}
          visibleMovingCount={replay.visibleMovingCount}
          visibleRouteCoverage={replay.visibleRouteCoverage}
          visibleWaitingCount={replay.visibleWaitingCount}
        />
      ) : view === "statistics" ? (
        <StatisticsPanel
          onSelectActivity={onSelectStatisticActivity}
          profile={profile}
          selectedActivity={selectedStatisticActivity}
        />
      ) : view === "items" ? (
        <ItemsPanel
          error={casesError}
          items={items}
          onFocusItem={onFocusItem}
          onPreviewItem={onPreviewItem}
          onSelectItem={onSelectItem}
          previewedItemId={previewedItemId}
          selectedItemId={selectedItemId}
          status={casesStatus}
        />
      ) : (
        <RoutesPanel
          onSelectRoute={onSelectRoute}
          routes={routes}
          selectedRouteId={selectedRouteId}
        />
      )}
    </div>
  );
}

function StatisticsPanel({
  profile,
  selectedActivity,
  onSelectActivity,
}: {
  profile: WorkbenchProfile | null;
  selectedActivity: string | null;
  onSelectActivity: (activity: string, trigger: HTMLButtonElement) => void;
}) {
  if (!profile) {
    return <p className="empty-state">{tr("Statistics are not available for this file.", "Für diese Datei sind keine Kennzahlen verfügbar.")}</p>;
  }
  return (
    <div className="route-reel-statistics">
      <dl className="route-reel-stat-summary">
        <div><dt>{tr("Items", "Vorgänge")}</dt><dd>{profile.caseCount}</dd></div>
        <div><dt>{tr("Events", "Ereignisse")}</dt><dd>{profile.eventCount}</dd></div>
        <div><dt>{tr("Activities", "Aktivitäten")}</dt><dd>{profile.activityCount}</dd></div>
        <div><dt>{tr("Median duration", "Median-Dauer")}</dt><dd>{profile.medianDuration}</dd></div>
      </dl>
      <section aria-labelledby="route-reel-activity-stats">
        <h3 id="route-reel-activity-stats">{tr("Most frequent activities", "Häufigste Aktivitäten")}</h3>
        <table className="route-reel-stat-table">
          <thead><tr><th>{tr("Activity", "Aktivität")}</th><th>{tr("Events", "Ereignisse")}</th></tr></thead>
          <tbody>{profile.topActivities.slice(0, 5).map(([activity, count]) => {
            const selected = selectedActivity === activity;
            return (
              <tr className={selected ? "is-selected" : undefined} key={activity}>
                <td>
                  <button
                    aria-controls="route-reel-map"
                    aria-pressed={selected}
                    onClick={(event) => onSelectActivity(activity, event.currentTarget)}
                    type="button"
                  >{activity}</button>
                </td>
                <td>{count}</td>
              </tr>
            );
          })}</tbody>
        </table>
      </section>
      <section aria-labelledby="route-reel-time-stats">
        <h3 id="route-reel-time-stats">{tr("Longest average waits", "Längste durchschnittliche Wartezeiten")}</h3>
        {profile.bottlenecks.length ? (
          <table className="route-reel-stat-table">
            <thead><tr><th>{tr("Connection", "Verbindung")}</th><th>{tr("Average wait", "Durchschnittliche Wartezeit")}</th></tr></thead>
            <tbody>{profile.bottlenecks.slice(0, 5).map(([connection, duration]) => <tr key={connection}><td>{connection}</td><td>{duration}</td></tr>)}</tbody>
          </table>
        ) : <p className="empty-state">{tr("Waiting-time statistics are not available for this file.", "Für diese Datei sind keine Wartezeitkennzahlen verfügbar.")}</p>}
      </section>
    </div>
  );
}

function ItemsPanel({
  status,
  error,
  items,
  previewedItemId,
  selectedItemId,
  onPreviewItem,
  onFocusItem,
  onSelectItem,
}: {
  status: "idle" | "loading" | "loaded" | "error";
  error: string;
  items: CaseSummary[];
  previewedItemId: string | null;
  selectedItemId: string | null;
  onPreviewItem: (itemId: string | null) => void;
  onFocusItem: (itemId: string | null) => void;
  onSelectItem: (itemId: string, trigger: HTMLButtonElement) => void;
}) {
  if (status === "loading") return <p className="empty-state">{tr("Loading items…", "Vorgänge werden geladen…")}</p>;
  if (error) return <ErrorMessage message={error} />;
  if (!items.length) return <p className="empty-state">{tr("No items match the current scope.", "Keine Vorgänge entsprechen dem aktuellen Umfang.")}</p>;
  return (
    <table className="route-reel-table route-reel-item-table">
      <caption className="sr-only">{tr(
        "Items in the current scope. Hover or focus an item to preview its path on the process map; click to keep the highlight.",
        "Vorgänge im aktuellen Umfang. Zeigen oder fokussieren Sie einen Vorgang, um seinen Pfad auf der Prozesskarte als Vorschau zu sehen; klicken Sie, um die Hervorhebung beizubehalten.",
      )}</caption>
      <thead><tr><th>#</th><th>{tr("Item", "Vorgang")}</th><th>{tr("Route", "Route")}</th><th>{tr("Events", "Ereignisse")}</th><th>{tr("Duration", "Dauer")}</th></tr></thead>
      <tbody>{items.map((item, index) => {
        const previewed = item.case_id === previewedItemId;
        const selected = item.case_id === selectedItemId;
        return (
          <tr
            className={`${previewed ? "is-previewed" : ""}${selected ? " is-selected" : ""}`.trim() || undefined}
            key={item.case_id}
            onPointerEnter={() => onPreviewItem(item.case_id)}
            onPointerLeave={() => onPreviewItem(null)}
          >
            <td>{index + 1}</td>
            <td>
              <button
                aria-controls="route-reel-map"
                aria-describedby={`route-reel-item-path-${index}`}
                aria-pressed={selected}
                aria-label={tr(
                  selected
                    ? `Remove item ${item.case_id} path highlight from the process map.`
                    : `Keep item ${item.case_id} path highlighted on the process map.`,
                  selected
                    ? `Pfadhervorhebung für Vorgang ${item.case_id} von der Prozesskarte entfernen.`
                    : `Pfad für Vorgang ${item.case_id} auf der Prozesskarte hervorgehoben lassen.`,
                )}
                className="route-reel-item-trigger"
                onBlur={() => onFocusItem(null)}
                onClick={(event) => onSelectItem(item.case_id, event.currentTarget)}
                onFocus={() => onFocusItem(item.case_id)}
                type="button"
              >
                <strong>{item.case_id}</strong>
              </button>
              <span className="sr-only" id={`route-reel-item-path-${index}`}>{tr(
                `Full route: ${item.variant.replaceAll(" -> ", " → ")}`,
                `Vollständige Route: ${item.variant.replaceAll(" -> ", " → ")}`,
              )}</span>
            </td>
            <td><span className="route-reel-item-route" title={item.variant}>{shortVariant(item.variant).replaceAll(" -> ", " → ")}</span></td>
            <td>{item.event_count.toLocaleString(localeTag())}</td>
            <td>{formatSeconds(item.duration_seconds)}</td>
          </tr>
        );
      })}</tbody>
    </table>
  );
}

function RoutesPanel({
  routes,
  selectedRouteId,
  onSelectRoute,
}: {
  routes: RouteRow[];
  selectedRouteId: string | null;
  onSelectRoute: (routeId: string, trigger: HTMLButtonElement) => void;
}) {
  if (!routes.length) return <p className="empty-state">{tr("No route data available.", "Keine Routendaten verfügbar.")}</p>;
  return (
    <table className="route-reel-table">
      <thead><tr><th>#</th><th>{tr("Route", "Route")}</th><th>{tr("Items", "Vorgänge")}</th><th>{tr("Share", "Anteil")}</th><th>{tr("Average", "Durchschnitt")}</th></tr></thead>
      <tbody>{routes.map((route) => {
        const selected = route.id === selectedRouteId;
        return (
          <tr className={selected ? "is-selected" : undefined} key={route.id}>
            <td>{route.rank}</td>
            <td>
              <button
                aria-controls="route-reel-map"
                aria-label={selected
                  ? tr(`Remove route ${route.rank} highlight`, `Hervorhebung für Route ${route.rank} aufheben`)
                  : tr(`Highlight route ${route.rank} on the process map`, `Route ${route.rank} auf der Prozesskarte hervorheben`)}
                aria-pressed={selected}
                className="route-reel-route-trigger"
                onClick={(event) => onSelectRoute(route.id, event.currentTarget)}
                title={route.sequence}
                type="button"
              >
                <strong>{route.sequence}</strong>
              </button>
            </td>
            <td>{route.items}</td><td>{route.share}</td><td>{route.duration}</td>
          </tr>
        );
      })}</tbody>
    </table>
  );
}
