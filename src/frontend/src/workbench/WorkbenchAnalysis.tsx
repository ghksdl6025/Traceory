import { type ReactFlowInstance } from "@xyflow/react";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type KeyboardEvent as ReactKeyboardEvent,
} from "react";
import { adaptProcessMap, decorateProcessMapReplay, type ProcessMapDetail, type WorkbenchFlowNode, type WorkbenchMapEdgeData } from "../adapters/processMapAdapter";
import { adaptProfile, formatSeconds } from "../adapters/profileAdapter";
import { localeTag, tr } from "../locale";
import { REPLAY_FRAME_DURATION_MS } from "../features/process-replay/ProcessReplayControls";
import type { CaseFilterContext } from "../types/api";
import { useWorkbench } from "./WorkbenchProvider";
import { shortVariant } from "./CaseFilters";
import { type ReelView, type RouteRow } from "./AdvancedMapReelBody";
import { AdvancedMapReel } from "./AdvancedMapReel";
import { AdvancedMapActivitySearch, AdvancedMapFilterDrawer } from "./AdvancedMapOverlays";
import { AdvancedMapToolbar } from "./AdvancedMapToolbar";
import { AdvancedProcessMap } from "./AdvancedProcessMap";
import { countCaseFilters, readCaseFilterFromUrl, sameCaseFilter } from "./caseFilterUrl";
import { updateExploreUrl } from "./exploreUrl";
import type { StoryDestinationContext } from "./workbenchTypes";
import { useProcessMapReplay } from "./useProcessMapReplay";
import { useAdvancedMapFilters } from "./useAdvancedMapFilters";
import { useAdvancedMapSelection } from "./useAdvancedMapSelection";
import {
  COLLAPSED_REEL_HEIGHT,
  MAX_REEL_HEIGHT,
  MIN_REEL_HEIGHT,
  readReelPreferences,
  readReelView,
  useRouteReelLayout,
} from "./useRouteReelLayout";

const OVERVIEW_MAP_MIN_ZOOM = 0.02;
const READABLE_MAP_MIN_ZOOM = 0.4;

export function MapScreen({ storyContext }: { storyContext?: StoryDestinationContext }) {
  const {
    setScreen,
    activeLog,
    profile,
    processMap,
    processMapMetric,
    processMapStatus,
    processMapError,
    setProcessMapMetric,
    retryProcessMap,
    cases,
    casesStatus,
    casesError,
    selectedCaseFilterKey,
    caseFilterContext,
    applyCaseFilterContext,
    variants,
    processContextStatus,
    processContextError,
    updateProcessContext,
    inferLogProcessContext,
  } = useWorkbench();
  const [processContextDraft, setProcessContextDraft] = useState("");
  const [editingProcessContext, setEditingProcessContext] = useState(false);
  const [flowInstance, setFlowInstance] = useState<ReactFlowInstance<WorkbenchFlowNode> | null>(null);
  const [activitySearchOpen, setActivitySearchOpen] = useState(false);
  const [activitySearchQuery, setActivitySearchQuery] = useState("");
  const [activitySearchIndex, setActivitySearchIndex] = useState(0);
  const mapCanvasRef = useRef<HTMLDivElement | null>(null);
  const activitySearchButtonRef = useRef<HTMLButtonElement | null>(null);
  const activitySearchInputRef = useRef<HTMLInputElement | null>(null);
  const mapFitFrameRef = useRef<number | null>(null);
  const mapFilters = useAdvancedMapFilters(caseFilterContext, casesStatus, applyCaseFilterContext);
  const reelLayout = useRouteReelLayout(activeLog?.log_id ?? null, processMapMetric);
  const {
    topVariantPaths,
    setTopVariantPaths,
    preferences: reelPreferences,
    setPreferences: setReelPreferences,
    view: reelView,
    height: reelHeight,
    isFullscreen,
    shellRef,
    bodyRef: reelBodyRef,
  } = reelLayout;
  const uiProfile = adaptProfile(profile, activeLog);
  const routeRows: RouteRow[] = variants?.variants.length
    ? variants.variants.slice(0, 5).map((variant, index) => ({
        id: variant.variant_id,
        rank: index + 1,
        activities: variant.activity_sequence,
        sequence: variant.activity_sequence.join(" → "),
        items: variant.case_count.toLocaleString(localeTag()),
        share: `${variant.percentage.toFixed(1)}%`,
        duration: formatSeconds(variant.average_duration_seconds),
      }))
    : (uiProfile?.topVariants ?? []).slice(0, 5).map(([sequence, count], index) => {
        const activities = sequence.split(" -> ").filter(Boolean);
        return {
          id: `profile-${index}`,
          rank: index + 1,
          activities,
          sequence: activities.join(" → "),
          items: count,
          share: "—",
          duration: "—",
        };
      });
  const itemRows = cases?.cases ?? [];
  const mapSelection = useAdvancedMapSelection(
    routeRows.map((route) => route.id),
    itemRows.map((item) => item.case_id),
    processMap?.nodes.map((node) => node.label) ?? [],
  );
  const {
    selectedRouteId,
    setSelectedRouteId,
    selectedItemId,
    setSelectedItemId,
    selectedStatisticActivity,
    setSelectedStatisticActivity,
    hoveredItemId,
    setHoveredItemId,
    focusedItemId,
    setFocusedItemId,
  } = mapSelection;
  const selectedRoute = routeRows.find((route) => route.id === selectedRouteId) ?? null;
  const selectedItem = itemRows.find((item) => item.case_id === selectedItemId) ?? null;
  const previewedItemId = hoveredItemId ?? focusedItemId ?? selectedItemId;
  const previewedItem = itemRows.find((item) => item.case_id === previewedItemId) ?? null;
  const itemPreviewIsTransient = Boolean(previewedItemId && previewedItemId !== selectedItemId);
  const previewedItemActivities = previewedItem?.variant.split(" -> ").filter(Boolean) ?? null;
  const activitySearchResults = (processMap?.nodes ?? [])
    .filter((node) => node.label.toLocaleLowerCase().includes(activitySearchQuery.trim().toLocaleLowerCase()))
    .slice(0, 8);
  const focusedStageLabels = reelView === "replay"
    ? []
    : selectedStatisticActivity
      ? [selectedStatisticActivity]
      : previewedItemActivities
        ?? selectedRoute?.activities
        ?? (storyContext?.findingId ? storyContext.stageLabels ?? [] : []);
  const cameraStageLabels = reelView === "replay"
    ? []
    : selectedStatisticActivity
      ? [selectedStatisticActivity]
      : selectedItem?.variant.split(" -> ").filter(Boolean)
        ?? selectedRoute?.activities
        ?? (storyContext?.findingId ? storyContext.stageLabels ?? [] : []);
  const replayScopeKey = JSON.stringify(caseFilterContext);
  const mapReplay = useProcessMapReplay(
    activeLog?.log_id ?? null,
    caseFilterContext,
    replayScopeKey,
    reelView === "replay",
  );
  const {
    replay,
    status: replayStatus,
    error: replayError,
    frameIndex: replayFrameIndex,
    playing: replayPlaying,
    speed: replaySpeed,
  } = mapReplay;
  const baseUiMap = useMemo(
    () => adaptProcessMap(processMap, processMapMetric, topVariantPaths, variants, focusedStageLabels, "horizontal", reelPreferences.mapDetail),
    [processMap, processMapMetric, topVariantPaths, variants, focusedStageLabels.join("|"), reelPreferences.mapDetail],
  );
  const replayFrame = reelView === "replay" ? replay?.frames[replayFrameIndex] ?? null : null;
  const uiMap = useMemo(
    () => decorateProcessMapReplay(baseUiMap, replayFrame, replayPlaying, REPLAY_FRAME_DURATION_MS / replaySpeed / 1000),
    [baseUiMap, replayFrame, replayPlaying, replaySpeed],
  );
  const cameraStageSet = new Set(cameraStageLabels);
  const cameraFocusedNodeIds = uiMap.nodes
    .filter((node) => cameraStageLabels.length > 0 && (node.data.kind !== "activity" || cameraStageSet.has(node.data.label)))
    .map((node) => node.id);
  const mapFitNodeIds = cameraFocusedNodeIds;
  const mapFitNodeKey = mapFitNodeIds.join("|");
  const cameraFocusActive = cameraStageLabels.length > 0;
  const mapCanKeepReadableScale = uiMap.nodes.length <= 10 && uiMap.flowEdges.length <= 16;
  const maxVariantPaths = Math.max(1, Math.min(50, variants?.variants.length ?? processMap?.edges.length ?? 1));
  const loadingMap = processMapStatus === "loading" || Boolean(activeLog && !processMap && !processMapError);
  const loadingContext = processContextStatus === "loading";
  const visibleActivities = uiMap.nodes.filter((node) => node.data.kind === "activity").length;
  const routeCoverage = variants
    ? Math.min(100, variants.variants.slice(0, Math.min(topVariantPaths, maxVariantPaths)).reduce((total, variant) => total + variant.percentage, 0))
    : null;
  const completeMap = reelPreferences.mapDetail === "complete";
  const scopeCount = processMap?.summary.case_count ?? cases?.filtered_cases ?? 0;
  const totalItems = cases?.total_cases ?? profile?.case_count ?? scopeCount;
  const scopeLabel = cases?.available_filters.find((filter) => filter.key === selectedCaseFilterKey)?.label
    ?? (selectedCaseFilterKey === "custom" ? tr("Custom filter", "Benutzerdefinierter Filter") : tr("All items", "Alle Vorgänge"));
  const activeFilterCount = countCaseFilters(caseFilterContext);
  const scopeDisplayLabel = caseFilterScopeLabel(caseFilterContext, scopeLabel);
  const visibleReplayEdgeKeys = new Set(baseUiMap.flowEdges.flatMap((edge) => {
    const data = edge.data as WorkbenchMapEdgeData | undefined;
    return data?.sourceLabel && data?.targetLabel ? [processReplayEdgeKey(data.sourceLabel, data.targetLabel)] : [];
  }));
  const visibleReplayCounts = replayFrame?.edges.reduce((summary, edge) => {
    if (visibleReplayEdgeKeys.has(processReplayEdgeKey(edge.source, edge.target))) {
      summary.moving += edge.moving_count;
      summary.waiting += edge.waiting_count;
    }
    return summary;
  }, { moving: 0, waiting: 0 }) ?? { moving: 0, waiting: 0 };
  const fitViewOptions = useMemo(() => ({
    maxZoom: 1.28,
    minZoom: cameraFocusActive || mapCanKeepReadableScale ? READABLE_MAP_MIN_ZOOM : OVERVIEW_MAP_MIN_ZOOM,
    nodes: mapFitNodeIds.length > 1 ? mapFitNodeIds.map((id) => ({ id })) : undefined,
    padding: reelView === "replay"
      ? { top: "48px" as const, right: 0.16, bottom: 0.16, left: 0.16 }
      : cameraFocusActive ? 0.16 : 0.12,
  }), [cameraFocusActive, mapCanKeepReadableScale, mapFitNodeKey, reelView]);

  const fitMap = useCallback((duration = 180) => {
    if (!flowInstance || !uiMap.nodes.length) return;
    if (mapFitFrameRef.current != null) cancelAnimationFrame(mapFitFrameRef.current);
    mapFitFrameRef.current = requestAnimationFrame(() => {
      mapFitFrameRef.current = requestAnimationFrame(() => {
        mapFitFrameRef.current = null;
        void flowInstance.fitView({ ...fitViewOptions, duration });
      });
    });
  }, [fitViewOptions, flowInstance, uiMap.nodes.length]);

  function openActivitySearch() {
    setActivitySearchOpen(true);
    setActivitySearchQuery("");
    setActivitySearchIndex(0);
    requestAnimationFrame(() => activitySearchInputRef.current?.focus());
  }

  function closeActivitySearch(restoreFocus = false) {
    setActivitySearchOpen(false);
    setActivitySearchQuery("");
    setActivitySearchIndex(0);
    if (restoreFocus) requestAnimationFrame(() => activitySearchButtonRef.current?.focus());
  }

  function chooseActivity(activity: string) {
    mapReplay.stop();
    setReelPreferences((current) => ({ ...current, view: "routes", collapsed: false }));
    mapSelection.chooseActivity(activity);
    closeActivitySearch();
    requestAnimationFrame(() => mapCanvasRef.current?.focus());
  }

  function openReel(view: ReelView, clearRoute = false, clearActivity = false) {
    setReelPreferences((current) => ({ ...current, view, collapsed: false }));
    if (clearRoute) setSelectedRouteId(null);
    if (clearActivity) setSelectedStatisticActivity(null);
    updateExploreUrl((params) => {
      params.set("reel", view);
      if (clearRoute) params.delete("route");
      if (clearActivity) params.delete("map_activity");
    });
  }

  function selectReelView(view: ReelView) {
    if (view === "replay") {
      mapSelection.clearItem();
      setHoveredItemId(null);
      setFocusedItemId(null);
      openReel("replay", true, true);
      return;
    }
    mapReplay.stop();
    if (view === "routes") {
      openReel("routes", false, true);
      mapSelection.clearItem();
    } else if (view === "statistics") {
      openReel("statistics", true);
      mapSelection.clearItem();
    } else {
      openReel("items", true, true);
    }
  }

  function selectMapMetric(metric: "frequency" | "performance") {
    setProcessMapMetric(metric);
    setReelPreferences((current) => ({ ...current, metric }));
    updateExploreUrl((params) => params.set("metric", metric));
  }

  function setVisibleRoutes(value: number) {
    setTopVariantPaths(value);
    setReelPreferences((current) => ({ ...current, visibleRoutes: value }));
  }

  function setMapDetail(detail: ProcessMapDetail) {
    setReelPreferences((current) => ({ ...current, mapDetail: detail }));
    updateExploreUrl((params) => params.set("map_detail", detail));
  }

  function handleReelTabKey(event: ReactKeyboardEvent<HTMLElement>) {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    const tabs = Array.from(event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="tab"]'));
    const currentIndex = tabs.indexOf(event.target as HTMLButtonElement);
    if (currentIndex < 0) return;
    event.preventDefault();
    const nextIndex = event.key === "Home"
      ? 0
      : event.key === "End"
        ? tabs.length - 1
        : (currentIndex + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
    tabs[nextIndex]?.focus();
    tabs[nextIndex]?.click();
  }

  function handleActivitySearchKey(event: ReactKeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const direction = event.key === "ArrowDown" ? 1 : -1;
      setActivitySearchIndex((current) => activitySearchResults.length
        ? (current + direction + activitySearchResults.length) % activitySearchResults.length
        : 0);
    } else if (event.key === "Enter" && activitySearchResults[activitySearchIndex]) {
      event.preventDefault();
      chooseActivity(activitySearchResults[activitySearchIndex].label);
    } else if (event.key === "Escape") {
      event.preventDefault();
      closeActivitySearch(true);
    }
  }

  function handleMapKey(event: ReactKeyboardEvent<HTMLDivElement>) {
    if (event.target !== event.currentTarget || !flowInstance) return;
    if (event.key === "+" || event.key === "=") {
      event.preventDefault();
      void flowInstance.zoomIn({ duration: 160 });
    } else if (event.key === "-") {
      event.preventDefault();
      void flowInstance.zoomOut({ duration: 160 });
    } else if (event.key === "0") {
      event.preventDefault();
      fitMap();
    }
  }

  useEffect(() => {
    setProcessContextDraft(activeLog?.process_context?.summary ?? "");
  }, [activeLog?.log_id, activeLog?.process_context?.summary]);

  useEffect(() => {
    const saved = readReelPreferences(activeLog?.log_id ?? null);
    const params = new URLSearchParams(window.location.search);
    const urlView = readReelView(params.get("reel"));
    const urlMetric = params.get("metric") === "performance" || params.get("metric") === "frequency"
      ? params.get("metric") as "frequency" | "performance"
      : null;
    const resolvedView = urlView ?? saved.view;
    const resolvedMapDetail = params.get("map_detail") === "complete" ? "complete" : saved.mapDetail;
    const resolvedMetric = storyContext?.findingType
      ? storyContext.findingType === "long_wait" ? "performance" : "frequency"
      : urlMetric ?? saved.metric;
    setReelPreferences({ ...saved, view: resolvedView, metric: resolvedMetric, mapDetail: resolvedMapDetail });
    setTopVariantPaths(saved.visibleRoutes);
    setSelectedRouteId(params.get("route"));
    setSelectedItemId(params.get("map_item"));
    setSelectedStatisticActivity(params.get("map_activity"));
    mapFilters.resetUndo();
    setProcessMapMetric(resolvedMetric);
    const urlFilter = readCaseFilterFromUrl(params);
    if (!sameCaseFilter(caseFilterContext, urlFilter)) void applyCaseFilterContext(urlFilter).catch(() => undefined);
    updateExploreUrl((nextParams) => {
      nextParams.set("reel", resolvedView);
      nextParams.set("metric", resolvedMetric);
      nextParams.set("map_detail", resolvedMapDetail);
    }, "replace");
  }, [activeLog?.log_id, storyContext?.findingType]);

  useEffect(() => {
    const restoreHistory = () => {
      const params = new URLSearchParams(window.location.search);
      const view = readReelView(params.get("reel")) ?? "routes";
      setReelPreferences((current) => ({ ...current, view, collapsed: false }));
      const requestedMetric = params.get("metric");
      const metric = requestedMetric === "performance" ? "performance" : "frequency";
      setProcessMapMetric(metric);
      setReelPreferences((current) => ({
        ...current,
        metric,
        mapDetail: params.get("map_detail") === "complete" ? "complete" : "readable",
      }));
      setSelectedRouteId(params.get("route"));
      setSelectedItemId(params.get("map_item"));
      setSelectedStatisticActivity(params.get("map_activity"));
      const urlFilter = readCaseFilterFromUrl(params);
      if (!sameCaseFilter(caseFilterContext, urlFilter)) void applyCaseFilterContext(urlFilter).catch(() => undefined);
    };
    window.addEventListener("popstate", restoreHistory);
    return () => window.removeEventListener("popstate", restoreHistory);
  }, [activeLog?.log_id, caseFilterContext, processMapMetric]);

  useEffect(() => {
    if (!storyContext?.findingType) return;
    const metric = storyContext.findingType === "long_wait" ? "performance" : "frequency";
    setProcessMapMetric(metric);
    setReelPreferences((current) => ({ ...current, metric }));
  }, [storyContext?.findingId, storyContext?.findingType]);

  useEffect(() => {
    const handleShortcut = (event: KeyboardEvent) => {
      const target = event.target;
      const typing = target instanceof HTMLInputElement
        || target instanceof HTMLTextAreaElement
        || target instanceof HTMLSelectElement
        || (target instanceof HTMLElement && target.isContentEditable);
      if (event.key === "Escape" && mapFilters.open) {
        event.preventDefault();
        mapFilters.closeDrawer();
      } else if (!typing && event.key === "Escape" && selectedItemId) {
        event.preventDefault();
        setFocusedItemId(null);
        mapSelection.clearItem();
      } else if (!typing && event.key === "Escape" && selectedRouteId) {
        event.preventDefault();
        mapSelection.clearRoute();
      } else if (!typing && event.key === "Escape" && selectedStatisticActivity) {
        event.preventDefault();
        mapSelection.clearStatistic();
      } else if (!typing && (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z") {
        if (!mapFilters.canUndo) return;
        event.preventDefault();
        void mapFilters.undo();
      } else if (!typing && !event.altKey && !event.ctrlKey && !event.metaKey && event.key === "/") {
        event.preventDefault();
        openActivitySearch();
      } else if (!typing && !event.altKey && !event.ctrlKey && !event.metaKey && event.key.toLowerCase() === "f") {
        event.preventDefault();
        if (!mapFilters.open) mapFilters.openDrawer();
      }
    };
    document.addEventListener("keydown", handleShortcut);
    return () => document.removeEventListener("keydown", handleShortcut);
  }, [mapFilters.open, mapFilters.canUndo, selectedItemId, selectedRouteId, selectedStatisticActivity]);

  useEffect(() => {
    fitMap();
    return () => {
      if (mapFitFrameRef.current != null) cancelAnimationFrame(mapFitFrameRef.current);
    };
  }, [fitMap]);

  useEffect(() => {
    const canvas = mapCanvasRef.current;
    if (!canvas || !flowInstance || !uiMap.nodes.length) return;
    const observer = new ResizeObserver(() => fitMap(0));
    observer.observe(canvas);
    return () => observer.disconnect();
  }, [fitMap, flowInstance, uiMap.nodes.length]);

  return (
    <div
      className={`map-layout route-reel-shell is-reel-${reelView}${previewedItem ? " is-item-previewing" : ""}${reelPreferences.collapsed ? " is-reel-collapsed" : ""}`}
      ref={shellRef}
      style={{ "--route-reel-height": `${reelHeight}px` } as CSSProperties}
    >
      <AdvancedMapToolbar
        activitySearch={{
          open: activitySearchOpen,
          buttonRef: activitySearchButtonRef,
          onToggle: () => activitySearchOpen ? closeActivitySearch(true) : openActivitySearch(),
        }}
        filters={{
          open: mapFilters.open,
          activeCount: activeFilterCount,
          undoCount: mapFilters.undoCount,
          busy: casesStatus === "loading",
          buttonRef: mapFilters.buttonRef,
          onToggle: (trigger) => mapFilters.open ? mapFilters.closeDrawer() : mapFilters.openDrawer(trigger),
          onUndo: () => void mapFilters.undo(),
        }}
        map={{
          metric: processMapMetric,
          detail: reelPreferences.mapDetail,
          complete: completeMap,
          visibleRoutes: topVariantPaths,
          maxRoutes: maxVariantPaths,
          fullscreen: isFullscreen,
          fullscreenEnabled: document.fullscreenEnabled,
          onMetricChange: selectMapMetric,
          onDetailChange: setMapDetail,
          onVisibleRoutesChange: setVisibleRoutes,
          onToggleFullscreen: () => void reelLayout.toggleFullscreen(),
        }}
        processContext={{
          log: activeLog,
          profile: uiProfile,
          loading: loadingContext,
          draft: processContextDraft,
          editing: editingProcessContext,
          error: processContextError,
          onInfer: () => void inferLogProcessContext(),
          onToggleEditing: () => setEditingProcessContext((value) => !value),
          onDraftChange: setProcessContextDraft,
          onSave: () => {
            void updateProcessContext(processContextDraft);
            setEditingProcessContext(false);
          },
        }}
        scope={{
          label: scopeDisplayLabel,
          count: scopeCount,
          total: totalItems,
          activeFilterCount,
          affectedCount: storyContext?.findingId ? storyContext.affectedCount ?? null : null,
          onOpen: () => setScreen("cases"),
        }}
        storyContext={storyContext}
      />

      <AdvancedMapActivitySearch
        activeIndex={activitySearchIndex}
        inputRef={activitySearchInputRef}
        onChoose={chooseActivity}
        onClose={() => closeActivitySearch(true)}
        onKeyDown={handleActivitySearchKey}
        onQueryChange={(query) => {
          setActivitySearchQuery(query);
          setActivitySearchIndex(0);
        }}
        open={activitySearchOpen}
        query={activitySearchQuery}
        results={activitySearchResults}
      />

      {mapFilters.undoMessage && <p aria-live="polite" className="route-reel-undo-status" role="status">{mapFilters.undoMessage}</p>}

      <AdvancedMapFilterDrawer
        closeButtonRef={mapFilters.closeButtonRef}
        context={caseFilterContext}
        filters={cases?.available_filters ?? []}
        logId={activeLog?.log_id ?? null}
        onApply={mapFilters.apply}
        onClose={mapFilters.closeDrawer}
        open={mapFilters.open}
        scopeCount={scopeCount}
        selectedFilterKey={selectedCaseFilterKey}
        status={casesStatus}
        totalItems={totalItems}
      />

      <AdvancedProcessMap
        canvasRef={mapCanvasRef}
        completeMap={completeMap}
        error={processMapError}
        fitViewOptions={fitViewOptions}
        graphKey={`${processMap?.selected_filter_key ?? "all"}-${processMapMetric}-${reelPreferences.mapDetail}-${storyContext?.findingId ?? "all"}-${Math.min(topVariantPaths, maxVariantPaths)}-${uiMap.nodes.length}-${uiMap.flowEdges.length}`}
        loading={loadingMap}
        map={uiMap}
        mapDetail={reelPreferences.mapDetail}
        maxVariantPaths={maxVariantPaths}
        metric={processMapMetric}
        minZoom={OVERVIEW_MAP_MIN_ZOOM}
        onInit={setFlowInstance}
        onKeyDown={handleMapKey}
        onRetry={retryProcessMap}
        playing={replayPlaying}
        previewedItem={previewedItem}
        previewIsTransient={itemPreviewIsTransient}
        processEdges={processMap?.edges ?? []}
        replayFrame={replayFrame}
        routeCoverage={routeCoverage}
        scopeCount={scopeCount}
        selectedRoute={selectedRoute}
        selectedStatisticActivity={selectedStatisticActivity}
        totalActivities={processMap?.summary.activity_count ?? visibleActivities}
        totalConnections={processMap?.summary.edge_count ?? uiMap.flowEdges.length}
        totalVariants={variants?.total_variants ?? maxVariantPaths}
        view={reelView}
        visibleActivities={visibleActivities}
        visibleReplayCounts={visibleReplayCounts}
        visibleRoutes={topVariantPaths}
      />

      <AdvancedMapReel
        body={{
          bodyRef: reelBodyRef,
          casesError,
          casesStatus,
          items: itemRows,
          onFocusItem: setFocusedItemId,
          onPreviewItem: setHoveredItemId,
          onSelectItem: mapSelection.selectItem,
          onSelectRoute: mapSelection.selectRoute,
          onSelectStatisticActivity: mapSelection.selectStatistic,
          previewedItemId,
          profile: uiProfile,
          replay: {
            replay,
            status: replayStatus,
            error: replayError,
            frameIndex: replayFrameIndex,
            playing: replayPlaying,
            speed: replaySpeed,
            visibleMovingCount: visibleReplayCounts.moving,
            visibleWaitingCount: visibleReplayCounts.waiting,
            visibleRouteCoverage: routeCoverage,
            onFrameChange: mapReplay.setFrameIndex,
            onPlayingChange: mapReplay.setPlaying,
            onRetry: () => void mapReplay.retry(),
            onSpeedChange: mapReplay.setSpeed,
          },
          routes: routeRows,
          selectedItemId,
          selectedRouteId,
          selectedStatisticActivity,
          view: reelView,
        }}
        collapsed={reelPreferences.collapsed}
        itemCount={itemRows.length}
        itemLabel={activeFilterCount > 0 ? tr("Filtered items", "Gefilterte Vorgänge") : tr("All items", "Alle Vorgänge")}
        onClearItem={() => mapSelection.clearItem(true)}
        onClearRoute={() => mapSelection.clearRoute(true)}
        onClearStatistic={() => mapSelection.clearStatistic(true)}
        onTabKeyDown={handleReelTabKey}
        onToggleCollapsed={reelLayout.toggleCollapsed}
        onViewChange={selectReelView}
        previewedItem={previewedItem}
        previewIsTransient={itemPreviewIsTransient}
        resize={{
          collapsedHeight: COLLAPSED_REEL_HEIGHT,
          minimumHeight: MIN_REEL_HEIGHT,
          maximumHeight: MAX_REEL_HEIGHT,
          currentHeight: reelPreferences.height,
          collapsed: reelPreferences.collapsed,
          onKeyDown: reelLayout.resizeWithKeyboard,
          onPointerCancel: reelLayout.stopResize,
          onPointerDown: reelLayout.startResize,
          onPointerMove: reelLayout.continueResize,
          onPointerUp: reelLayout.stopResize,
        }}
        routeCount={routeRows.length}
        routeCoverage={routeCoverage}
        scopeCount={scopeCount}
        scopeLabel={scopeDisplayLabel}
        selectedRoute={selectedRoute}
        selectedStatisticActivity={selectedStatisticActivity}
        totalVariants={variants?.total_variants ?? routeRows.length}
        view={reelView}
      />
    </div>
  );
}

function caseFilterScopeLabel(context: CaseFilterContext, fallback: string): string {
  const variants = context.variants?.length ? context.variants : context.variant ? [context.variant] : [];
  if (variants.length === 1) return tr(`Route: ${shortVariant(variants[0])}`, `Route: ${shortVariant(variants[0])}`);
  if (variants.length > 1) return tr(`${variants.length} routes`, `${variants.length} Routen`);
  if (context.activity) return tr(`Step: ${context.activity}`, `Schritt: ${context.activity}`);
  const count = countCaseFilters(context);
  return count > 0
    ? tr(
        `${fallback} · ${count} ${count === 1 ? "condition" : "conditions"}`,
        `${fallback} · ${count} ${count === 1 ? "Bedingung" : "Bedingungen"}`,
      )
    : fallback;
}

function processReplayEdgeKey(source: string, target: string): string {
  return `${source}\u0000${target}`;
}
