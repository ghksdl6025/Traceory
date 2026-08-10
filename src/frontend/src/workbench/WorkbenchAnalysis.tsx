import {
  Background,
  Controls,
  ReactFlow,
} from "@xyflow/react";
import { useEffect, useMemo, useState } from "react";
import { adaptProcessMap } from "../adapters/processMapAdapter";
import { adaptProfile, formatSeconds } from "../adapters/profileAdapter";
import { getCaseFilterOptions } from "../api/cases";
import { getSourceRow } from "../api/logs";
import { localeTag, tr } from "../locale";
import { edgeTypes, nodeTypes } from "../features/process-map/ProcessMapGraph";
import type {
  CaseFilterContext,
  CaseFilterMetadataResponse,
  SourceRowResponse,
} from "../types/api";
import { useWorkbench } from "./WorkbenchProvider";
import type { StoryDestinationContext } from "./workbenchTypes";

import {
  CaseFilterGroups,
  Collapsible,
  ErrorMessage,
  formatShortDateTime,
  LoadingMetric,
  LoadingPanel,
  MapLoadingOverlay,
  Metric,
  MetricToggle,
  OverviewTabs,
  PageIntro,
  Table,
  TransitionList,
  VariantComparisonPanel,
  VariantTable,
} from "./WorkbenchUi";

export function MapScreen({ storyContext }: { storyContext?: StoryDestinationContext }) {
  const {
    setScreen,
    activeLog,
    profile,
    profileStatus,
    processMap,
    processMapMetric,
    processMapStatus,
    processMapError,
    setProcessMapMetric,
    retryProcessMap,
    variants,
    processContextStatus,
    processContextError,
    updateProcessContext,
    inferLogProcessContext,
  } = useWorkbench();
  const [topVariantPaths, setTopVariantPaths] = useState(50);
  const [processContextDraft, setProcessContextDraft] = useState("");
  const [editingProcessContext, setEditingProcessContext] = useState(false);
  const uiProfile = adaptProfile(profile, activeLog);
  const focusedStageLabels = storyContext?.findingId ? storyContext.stageLabels ?? [] : [];
  const uiMap = useMemo(
    () => adaptProcessMap(processMap, processMapMetric, topVariantPaths, variants, focusedStageLabels),
    [processMap, processMapMetric, topVariantPaths, variants, focusedStageLabels.join("|")],
  );
  const focusedMapNodes = uiMap.nodes.filter((node) => node.data.isHighlighted).map((node) => ({ id: node.id }));
  const maxVariantPaths = Math.max(1, Math.min(50, variants?.variants.length ?? processMap?.edges.length ?? 1));
  const loadingProfile = profileStatus === "loading";
  const loadingMap = processMapStatus === "loading" || Boolean(activeLog && !processMap && !processMapError);
  const loadingContext = processContextStatus === "loading";

  useEffect(() => {
    setProcessContextDraft(activeLog?.process_context?.summary ?? "");
  }, [activeLog?.log_id, activeLog?.process_context?.summary]);

  useEffect(() => {
    if (!storyContext?.findingType) return;
    setProcessMapMetric(storyContext.findingType === "long_wait" ? "performance" : "frequency");
  }, [storyContext?.findingId, storyContext?.findingType]);

  return (
    <div className="map-layout">
      <section className="center-panel">
        <PageIntro title={tr("Advanced process analysis", "Erweiterte Prozessanalyse")} description={tr("Explore the full process map and detailed performance evidence.", "Untersuchen Sie die vollständige Prozesskarte und detaillierte Leistungsnachweise.")} />
        <OverviewTabs active="map" onChange={setScreen} />
        {activeLog && (
          <section className="process-context-card">
            <div className="process-context-heading">
              <div>
                <p className="eyebrow">{tr("PROCESS SUMMARY", "PROZESSÜBERSICHT")}</p>
                <h3>{tr("What this work file shows", "Was diese Arbeitsdatei zeigt")}</h3>
              </div>
              <div className="button-row">
                <button
                  className="ghost icon-button"
                  disabled={processContextStatus === "loading"}
                  onClick={() => void inferLogProcessContext()}
                  type="button"
                >
                  {processContextStatus === "loading" ? tr("Asking AI...", "KI wird gefragt...") : tr("Ask AI", "KI fragen")}
                </button>
                <button className="ghost icon-button" onClick={() => setEditingProcessContext((value) => !value)} type="button">
                  {"\u270E"} {tr("Edit", "Bearbeiten")}
                </button>
              </div>
            </div>
            {editingProcessContext ? (
              <>
                <textarea
                  aria-label={tr("Process context", "Prozesskontext")}
                  onChange={(event) => setProcessContextDraft(event.target.value)}
                  value={processContextDraft}
                />
                <div className="button-row">
                  <button
                    disabled={processContextStatus === "loading"}
                    onClick={() => {
                      void updateProcessContext(processContextDraft);
                      setEditingProcessContext(false);
                    }}
                    type="button"
                  >
                    {processContextStatus === "loading" ? tr("Saving...", "Wird gespeichert...") : tr("Save context", "Kontext speichern")}
                  </button>
                  {processContextError && <span className="error-text">{processContextError}</span>}
                </div>
              </>
            ) : loadingContext ? (
              <LoadingPanel title={tr("Asking AI...", "KI wird gefragt...")} text={tr("Checking step names and file details.", "Schrittnamen und Dateidetails werden geprüft.")} />
            ) : (
              <p className="process-context-summary">
                {activeLog.process_context?.summary
                  ?? (uiProfile
                    ? tr(
                        `We found ${uiProfile.activityCount} activities across ${uiProfile.caseCount} cases. AI can add a plain-language process description.`,
                        `Wir haben ${uiProfile.activityCount} Aktivitäten in ${uiProfile.caseCount} Fällen gefunden. Die KI kann eine verständliche Prozessbeschreibung ergänzen.`,
                      )
                    : tr("The process summary will appear after the work file is ready.", "Die Prozessübersicht erscheint, sobald die Arbeitsdatei bereit ist."))}
              </p>
            )}
            {uiProfile && (
              <div className="process-summary-facts">
                <div><span>{tr("Items analyzed", "Analysierte Vorgänge")}</span><strong>{uiProfile.caseCount}</strong></div>
                <div><span>{tr("Events checked", "Geprüfte Ereignisse")}</span><strong>{uiProfile.eventCount}</strong></div>
                <div>
                  <span>{tr("Longest average wait", "Längste durchschnittliche Wartezeit")}</span>
                  <strong>{uiProfile.bottlenecks[0]?.[1] ?? tr("No delay found", "Keine Verzögerung gefunden")}</strong>
                  {uiProfile.bottlenecks[0]?.[0] && <small title={uiProfile.bottlenecks[0][0]}>{uiProfile.bottlenecks[0][0]}</small>}
                </div>
              </div>
            )}
            {processContextError && <span className="error-text">{processContextError}</span>}
          </section>
        )}
        {storyContext?.analysis && (
          <section className="panel finding-analysis" aria-labelledby="finding-analysis-title">
            <div>
              <p className="eyebrow">{tr("SELECTED SIGNAL", "AUSGEWÄHLTER HINWEIS")}</p>
              <h3 id="finding-analysis-title">{tr("Evidence behind this wait", "Belege für diese Wartezeit")}</h3>
            </div>
            <div className="finding-analysis-metrics">
              <div><span>{tr("Median", "Median")}</span><strong>{formatSeconds(storyContext.analysis.typicalMedianWaitingSeconds)}</strong></div>
              <div><span>p90</span><strong>{formatSeconds(storyContext.analysis.p90WaitingSeconds)}</strong></div>
              <div><span>{tr("Review threshold", "Prüfschwelle")}</span><strong>{formatSeconds(storyContext.analysis.reviewThresholdSeconds)}</strong></div>
              <div><span>{tr("Comparable / excluded", "Vergleichbar / ausgeschlossen")}</span><strong>{storyContext.analysis.sampleCount.toLocaleString()} / {storyContext.analysis.excludedCount.toLocaleString()}</strong></div>
            </div>
            <div className="finding-analysis-grid">
              <div>
                <h4>{tr("Waiting-time trend", "Trend der Wartezeit")}</h4>
                {storyContext.analysis.trend.length ? (
                  <>
                    <small className="muted">{tr(`Latest ${Math.min(12, storyContext.analysis.trend.length)} of ${storyContext.analysis.trend.length} periods`, `Letzte ${Math.min(12, storyContext.analysis.trend.length)} von ${storyContext.analysis.trend.length} Zeiträumen`)}</small>
                    <table>
                      <thead><tr><th>{tr("Period", "Zeitraum")}</th><th>{tr("Median", "Median")}</th><th>{tr("Flagged", "Markiert")}</th><th>n</th></tr></thead>
                      <tbody>{storyContext.analysis.trend.slice(-12).map((point) => <tr key={point.period}><td>{point.period}</td><td>{formatSeconds(point.median_waiting_seconds)}</td><td>{point.flagged_count.toLocaleString()}</td><td>{point.sample_count.toLocaleString()}</td></tr>)}</tbody>
                    </table>
                  </>
                ) : <p className="muted">{tr("No dated trend is available.", "Kein datierter Trend verfügbar.")}</p>}
              </div>
              <div>
                <h4>{tr("Most common routes", "Häufigste Routen")}</h4>
                <p><b>{tr("Typical", "Typisch")}:</b> {storyContext.analysis.typicalTopRoute.join(" → ") || "—"}</p>
                <p><b>{tr("Flagged", "Markiert")}:</b> {storyContext.analysis.flaggedTopRoute.join(" → ") || "—"}</p>
                {storyContext.analysis.segmentUnavailableReason && <p className="muted"><b>{tr("Segment comparison unavailable", "Segmentvergleich nicht verfügbar")}:</b> {storyContext.analysis.segmentUnavailableReason}</p>}
              </div>
            </div>
          </section>
        )}
        <div className="page-toolbar" aria-label={tr("Process map controls", "Steuerung der Prozesskarte")}>
          <div className="segmented">
            <MetricToggle metric="frequency" active={processMapMetric} onSelect={setProcessMapMetric} />
            <MetricToggle metric="performance" active={processMapMetric} onSelect={setProcessMapMetric} />
          </div>
          <label className="inline-slider">
            {tr("Variant paths", "Variantenpfade")} <strong>{Math.min(topVariantPaths, maxVariantPaths)}</strong>
            <input
              max={maxVariantPaths}
              min={1}
              onChange={(event) => setTopVariantPaths(Number(event.target.value))}
              type="range"
              value={Math.min(topVariantPaths, maxVariantPaths)}
            />
          </label>
        </div>

        {processMapError && <ErrorMessage message={processMapError} onRetry={retryProcessMap} />}

        <div className="map-canvas">
          {loadingMap && <MapLoadingOverlay label={tr("Building process map...", "Prozesskarte wird erstellt...")} />}
          {uiMap.nodes.length ? (
            <ReactFlow
              edges={uiMap.flowEdges}
              defaultViewport={{ x: 80, y: 40, zoom: 0.95 }}
              key={`${processMap?.selected_filter_key ?? "all"}-${processMapMetric}-${storyContext?.findingId ?? "all"}-${Math.min(topVariantPaths, maxVariantPaths)}-${uiMap.nodes.length}-${uiMap.flowEdges.length}`}
              fitView
              fitViewOptions={{ maxZoom: 1.3, minZoom: 0.04, nodes: focusedMapNodes.length > 1 ? focusedMapNodes : undefined, padding: storyContext?.findingId ? 0.16 : 0.03 }}
              minZoom={0.04}
              nodes={uiMap.nodes}
              nodesConnectable={false}
              nodesDraggable={false}
              edgeTypes={edgeTypes}
              nodeTypes={nodeTypes}
              proOptions={{ hideAttribution: true }}
            >
              <Background />
              <Controls />
            </ReactFlow>
          ) : !loadingMap && (
            <p className="empty-state">{tr("No process map data available.", "Keine Prozesskartendaten verfügbar.")}</p>
          )}
        </div>
      </section>
      <aside className="right-panel inspector-panel">
        <h2>{tr("Inspector", "Details")}</h2>
        {loadingProfile ? <LoadingMetric label={tr("Items", "Vorgänge")} /> : <Metric label={tr("Items", "Vorgänge")} value={uiProfile?.caseCount ?? tr("Not available", "Nicht verfügbar")} />}
        {loadingProfile ? <LoadingMetric label={tr("Events", "Events")} /> : <Metric label={tr("Events", "Events")} value={uiProfile?.eventCount ?? tr("Not available", "Nicht verfügbar")} />}
        {loadingProfile ? <LoadingMetric label={tr("Activities", "Aktivitäten")} /> : <Metric label={tr("Activities", "Aktivitäten")} value={uiProfile?.activityCount ?? tr("Not available", "Nicht verfügbar")} />}
        {loadingMap ? <LoadingMetric label={tr("Edges", "Kanten")} /> : <Metric label={tr("Edges", "Kanten")} value={String(processMap?.summary.edge_count ?? 0)} />}
        {loadingMap ? <LoadingMetric label={tr("Start activities", "Startaktivitäten")} /> : <Metric label={tr("Start activities", "Startaktivitäten")} value={String(processMap?.summary.start_activity_count ?? 0)} />}
        {loadingMap ? <LoadingMetric label={tr("End activities", "Endaktivitäten")} /> : <Metric label={tr("End activities", "Endaktivitäten")} value={String(processMap?.summary.end_activity_count ?? 0)} />}
        {uiMap.warnings.length > 0 && (
          <section className="warning-panel">
            <h3>{tr("Map warnings", "Hinweise zur Karte")}</h3>
            <ul>{uiMap.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>
          </section>
        )}
        <TransitionList rows={uiMap.edges.slice(0, 8)} />
      </aside>
    </div>
  );
}

export function StatisticsScreen() {
  const { activeLog, profile, profileStatus, profileError, retryProfile, variants, variantsStatus, variantsError, retryVariants, setScreen } = useWorkbench();
  const uiProfile = adaptProfile(profile, activeLog);
  const calculatedKpis = profile?.domain_kpis ?? [];

  if (profileStatus === "loading") return <section className="panel">{tr("Loading statistics...", "Kennzahlen werden geladen...")}</section>;
  if (profileError) return <ErrorMessage message={profileError} onRetry={retryProfile} />;
  if (!uiProfile) return <section className="panel">{tr("Add a work file to view statistics.", "Fügen Sie eine Arbeitsdatei hinzu, um Kennzahlen anzuzeigen.")}</section>;

  return (
    <div className="screen-grid">
      <div>
        <PageIntro title={tr("Advanced process analysis", "Erweiterte Prozessanalyse")} description={tr("Review detailed process measures and execution paths.", "Prüfen Sie detaillierte Prozesskennzahlen und Ablaufpfade.")} />
        <OverviewTabs active="statistics" onChange={setScreen} />
      </div>
      <section className="panel kpi-grid">
        <Metric className="primary-kpi" label={tr("Items", "Vorgänge")} value={uiProfile.caseCount} />
        <Metric className="primary-kpi" label="Events" value={uiProfile.eventCount} />
        <Metric className="primary-kpi" label={tr("Activities", "Aktivitäten")} value={uiProfile.activityCount} />
        <Metric className="primary-kpi time-range-kpi" label={tr("Time range", "Zeitraum")} value={uiProfile.timeRange} />
        <Metric className="primary-kpi" label={tr("Avg duration", "Ø Dauer")} value={uiProfile.averageDuration} />
        <Metric className="primary-kpi" label={tr("Median duration", "Median-Dauer")} value={uiProfile.medianDuration} />
      </section>
      {calculatedKpis.length > 0 && (
        <section className="panel domain-kpi-panel">
          <h3>{"\u2605"} {tr("Agent-suggested domain KPIs", "Vom Agenten vorgeschlagene Domänen-KPIs")}</h3>
          <p className="muted">{tr("Calculated when the current work file has enough matching evidence. Hover a card to see the calculation reference.", "Wird berechnet, wenn die aktuelle Arbeitsdatei genügend passende Nachweise enthält. Bewegen Sie den Mauszeiger über eine Karte, um die Berechnungsgrundlage zu sehen.")}</p>
          <div className="domain-kpi-grid">
            {calculatedKpis.map((kpi) => (
              <article className="domain-kpi-card" key={kpi.label}>
                <span>{"\u2605"} {kpi.label}</span>
                <strong>{kpi.value}</strong>
                <div className="domain-kpi-tooltip">
                  <strong>{tr("Reference", "Referenz")}</strong>
                  <p>{kpi.reference}</p>
                </div>
              </article>
            ))}
          </div>
        </section>
      )}
      <Collapsible title={tr("Top activities", "Häufigste Aktivitäten")} open>
        <Table title="" columns={[tr("Activity", "Aktivität"), "Events"]} rows={uiProfile.topActivities.slice(0, 5)} />
      </Collapsible>
      {variantsError && <ErrorMessage message={variantsError} onRetry={retryVariants} />}
      <Collapsible title={tr("Variants", "Varianten")}>
        {variantsStatus === "loading" ? (
          <section className="panel">{tr("Loading variants...", "Varianten werden geladen...")}</section>
        ) : variants ? (
          <VariantTable variants={variants} limit={5} />
        ) : (
          <Table title="" columns={[tr("Sequence", "Sequenz"), tr("Items", "Vorgänge")]} rows={uiProfile.topVariants.slice(0, 5)} />
        )}
      </Collapsible>
      <Collapsible title={tr("Compare variants", "Varianten vergleichen")}>
        <VariantComparisonPanel logId={activeLog?.log_id ?? null} variants={variants} />
      </Collapsible>
      <Collapsible title={tr("Bottleneck candidates", "Engpasskandidaten")}>
        <Table title="" columns={[tr("Transition", "Übergang"), tr("Avg waiting", "Ø Wartezeit")]} rows={uiProfile.bottlenecks.slice(0, 5)} />
      </Collapsible>
    </div>
  );
}

function eventElapsedLabel(previousTimestamp: string | null, timestamp: string | null): string | null {
  if (!previousTimestamp || !timestamp) return null;
  const elapsedSeconds = (new Date(timestamp).getTime() - new Date(previousTimestamp).getTime()) / 1000;
  return Number.isFinite(elapsedSeconds) && elapsedSeconds >= 0 ? formatSeconds(elapsedSeconds) : null;
}

export function CasesScreen({ storyContext }: { storyContext?: StoryDestinationContext }) {
  const {
    cases,
    casesStatus,
    casesError,
    selectedCaseFilterKey,
    caseFilterContext,
    setCaseFilter,
    applyCaseFilterContext,
    activeLog,
    processMap,
    processMapMetric,
    processMapStatus,
    processMapError,
    setProcessMapMetric,
    retryProcessMap,
    selectedCase,
    selectedCaseStatus,
    selectedCaseError,
    selectCase,
  } = useWorkbench();
  const [cohortSearch, setCohortSearch] = useState("");
  const [sourceRow, setSourceRow] = useState<SourceRowResponse | null>(null);
  const [sourceError, setSourceError] = useState("");
  const [selectedEventIndex, setSelectedEventIndex] = useState(0);
  const [autoSelectedContextKey, setAutoSelectedContextKey] = useState<string | null>(null);
  const selectedFilter = cases?.available_filters.find((filter) => filter.key === selectedCaseFilterKey);
  const maxPaths = Math.max(1, Math.min(200, processMap?.edges.length ?? 1));
  const [visiblePaths, setVisiblePaths] = useState(maxPaths);
  const selectedVisiblePaths = Math.min(visiblePaths, maxPaths);
  const uiMap = useMemo(
    () => adaptProcessMap(processMap, processMapMetric, selectedVisiblePaths, null),
    [processMap, processMapMetric, selectedVisiblePaths],
  );

  useEffect(() => {
    setVisiblePaths(maxPaths);
  }, [maxPaths, selectedCaseFilterKey]);

  const cohortIds = useMemo(() => {
    const query = cohortSearch.trim().toLocaleLowerCase();
    return (storyContext?.affectedCaseIds ?? []).filter((caseId) => !query || caseId.toLocaleLowerCase().includes(query));
  }, [cohortSearch, storyContext?.affectedCaseIds]);
  useEffect(() => {
    if (!storyContext?.findingId || !storyContext.affectedCaseIds?.length) return;
    const contextKey = `${storyContext.findingId}:${storyContext.caseId ?? ""}`;
    if (autoSelectedContextKey === contextKey) return;
    const initialCaseId = storyContext.caseId && storyContext.affectedCaseIds.includes(storyContext.caseId)
      ? storyContext.caseId
      : storyContext.affectedCaseIds[0];
    setAutoSelectedContextKey(contextKey);
    void selectCase(initialCaseId);
  }, [autoSelectedContextKey, storyContext?.findingId, storyContext?.caseId, storyContext?.affectedCaseIds]);

  useEffect(() => {
    setSelectedEventIndex(Math.max(0, (selectedCase?.events.length ?? 1) - 1));
    setSourceRow(null);
  }, [selectedCase?.case_id]);

  const selectedEvidence = storyContext?.evidenceRefs?.filter((reference) => reference.case_id === selectedCase?.case_id) ?? [];
  const selectedEvent = selectedCase?.events[selectedEventIndex];
  const mappedEventColumns = new Set([
    cases?.mapping.case_id_column,
    cases?.mapping.activity_column,
    cases?.mapping.timestamp_column,
    "source_row_number",
  ].filter((column): column is string => Boolean(column)));
  const selectedEventAttributes = Object.entries(selectedEvent?.attributes ?? {})
    .filter(([column]) => !column.startsWith("_") && !mappedEventColumns.has(column));
  const cohortExportHref = storyContext?.findingId && storyContext.affectedCaseIds
    ? `data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify({
      finding_id: storyContext.findingId,
      finding_algorithm_version: storyContext.algorithmVersion,
      scope: storyContext.scope,
      affected_case_ids: storyContext.affectedCaseIds,
    }, null, 2))}`
    : "";

  async function selectSource(reference: NonNullable<StoryDestinationContext["evidenceRefs"]>[number]) {
    if (!reference.source_log_id || !reference.source_row_number) return;
    setSourceRow(null);
    setSourceError("");
    try {
      setSourceRow(await getSourceRow(reference.source_log_id, reference.source_row_number));
    } catch (error) {
      setSourceError(error instanceof Error ? error.message : tr("The source row could not be loaded.", "Die Quellzeile konnte nicht geladen werden."));
    }
  }

  if (storyContext?.findingId && storyContext.affectedCaseIds) {
    return (
      <div className="finding-cohort-layout">
        <section className="panel finding-cohort-list">
          <PageIntro title={tr("Affected items", "Betroffene Vorgänge")} description={storyContext.findingTitle ?? ""} />
          <div className="page-toolbar">
            <label>{tr("Search affected items", "Betroffene Vorgänge suchen")}<input onChange={(event) => setCohortSearch(event.target.value)} placeholder={tr("Search by item ID", "Nach Vorgangs-ID suchen")} type="search" value={cohortSearch} /></label>
            <a className="button-link ghost" download={`${storyContext.findingId}-affected-items.json`} href={cohortExportHref}>{tr("Export affected items", "Betroffene Vorgänge exportieren")}</a>
          </div>
          <p><strong>{cohortIds.length.toLocaleString(localeTag())}</strong> {tr(`of ${storyContext.affectedCaseIds.length.toLocaleString(localeTag())} affected items`, `von ${storyContext.affectedCaseIds.length.toLocaleString(localeTag())} betroffenen Vorgängen`)}</p>
          <div className="finding-cohort-items" aria-label={tr("Affected items", "Betroffene Vorgänge")}>
            {cohortIds.map((caseId, index) => (
              <button aria-pressed={selectedCase?.case_id === caseId} className="process-story-list-item" data-tour={index === 0 ? "affected-case" : undefined} key={caseId} onClick={() => { setSourceRow(null); setSourceError(""); void selectCase(caseId); }} type="button">
                <strong>{caseId}</strong>
                <span>{tr("View timeline and source records", "Zeitverlauf und Quelldatensätze anzeigen")}</span>
              </button>
            ))}
          </div>
        </section>
        <section className="panel finding-cohort-detail" aria-live="polite">
          {!selectedCase && selectedCaseStatus !== "loading" && <p className="empty-state">{tr("Select an affected item to inspect its timeline and source records.", "Wählen Sie einen betroffenen Vorgang aus, um Zeitverlauf und Quelldatensätze zu prüfen.")}</p>}
          {selectedCaseStatus === "loading" && <p>{tr("Loading item timeline…", "Vorgangsverlauf wird geladen…")}</p>}
          {selectedCaseError && <ErrorMessage message={selectedCaseError} />}
          {selectedCase && (
            <>
              <header className="finding-case-hero" data-tour="case-detail">
                <div>
                  <span className="eyebrow">{tr("Affected item", "Betroffener Vorgang")}</span>
                  <h2>{selectedCase.case_id}</h2>
                  <p>{tr("Included in", "Enthalten in")}: <strong>{storyContext.findingTitle}</strong></p>
                </div>
                <div className="finding-case-metrics">
                  <span><strong>{selectedCase.event_count.toLocaleString(localeTag())}</strong>{tr(" events", " Ereignisse")}</span>
                  <span><strong>{formatSeconds(selectedCase.duration_seconds)}</strong>{tr(" total duration", " Gesamtdauer")}</span>
                </div>
              </header>

              <section className="finding-case-section" aria-labelledby="finding-case-timeline-title">
                <div className="finding-case-section-title">
                  <h3 id="finding-case-timeline-title">{tr("Item timeline", "Vorgangsverlauf")}</h3>
                  <span>{tr("Select an event for its attributes", "Ereignis für Attribute auswählen")}</span>
                </div>
                <div className="finding-event-timeline" role="list">
                  {selectedCase.events.map((event, index) => {
                    const elapsed = eventElapsedLabel(selectedCase.events[index - 1]?.timestamp ?? null, event.timestamp);
                    return (
                      <button
                        aria-pressed={selectedEventIndex === index}
                        className="finding-event"
                        key={`${event.activity}-${event.timestamp ?? ""}-${index}`}
                        onClick={() => { setSelectedEventIndex(index); setSourceRow(null); }}
                        role="listitem"
                        type="button"
                      >
                        <span className="finding-event-index">{index + 1}</span>
                        <span className="finding-event-copy">
                          <strong>{event.activity}</strong>
                          <small>{event.timestamp ? formatShortDateTime(event.timestamp) : tr("Time unavailable", "Zeit nicht verfügbar")}</small>
                        </span>
                        {elapsed && <span className="finding-event-elapsed">+{elapsed}</span>}
                      </button>
                    );
                  })}
                </div>
              </section>

              {selectedEvent && (
                <section className="finding-event-detail" aria-live="polite">
                  <div className="finding-case-section-title">
                    <h3>{tr("Selected event", "Ausgewähltes Ereignis")}</h3>
                    <span>{selectedEventIndex + 1} / {selectedCase.events.length}</span>
                  </div>
                  <div className="finding-event-heading">
                    <strong>{selectedEvent.activity}</strong>
                    <span>{selectedEvent.timestamp ? formatShortDateTime(selectedEvent.timestamp) : tr("Time unavailable", "Zeit nicht verfügbar")}</span>
                  </div>
                  <h4>{tr("Event attributes", "Ereignisattribute")}</h4>
                  {selectedEventAttributes.length ? (
                    <dl className="finding-event-attributes">
                      {selectedEventAttributes.map(([column, value]) => <div key={column}><dt>{column}</dt><dd>{String(value ?? "")}</dd></div>)}
                    </dl>
                  ) : <p className="muted">{tr("No additional attributes were recorded for this event.", "Für dieses Ereignis wurden keine zusätzlichen Attribute aufgezeichnet.")}</p>}
                </section>
              )}

              <section className="finding-case-section">
              <div className="finding-case-section-title">
                <h3>{tr("Finding evidence", "Nachweis zum Hinweis")}</h3>
                <span>{tr("Open the original spreadsheet row", "Originale Tabellenzeile öffnen")}</span>
              </div>
              {selectedEvidence.length ? selectedEvidence.map((reference) => (
                <button className="process-story-list-item" disabled={!reference.source_log_id || !reference.source_row_number} key={`${reference.source_log_id}:${reference.source_row_number}`} onClick={() => void selectSource(reference)} type="button">
                  <strong>{reference.label}</strong>
                  <span>{reference.source_filename}, {tr("row", "Zeile")} {reference.source_row_number}</span>
                </button>
              )) : <p className="muted">{tr("No source-row reference is included for this item; its event timeline remains available above.", "Für diesen Vorgang ist kein Quellzeilenverweis enthalten; der Ereignisverlauf bleibt oben verfügbar.")}</p>}
              {sourceError && <ErrorMessage message={sourceError} />}
              {sourceRow && (
                <details className="finding-source-row" open>
                  <summary>{tr("Original row values", "Werte der Originalzeile")}</summary>
                  <dl className="process-story-source-values">
                    {Object.entries(sourceRow.values).map(([column, value]) => <div key={column}><dt>{column}</dt><dd>{String(value ?? "")}</dd></div>)}
                  </dl>
                </details>
              )}
              </section>
            </>
          )}
        </section>
      </div>
    );
  }

  return (
    <div className="cases-layout">
      <section className="panel table-panel">
        <PageIntro title={tr("Items", "Vorgänge")} description={tr("Filter item groups and inspect the filtered process map.", "Filtern Sie Vorgangsgruppen und prüfen Sie die gefilterte Prozesskarte.")} />
        <div className="case-filter-card">
          <h3>{tr("Filter items", "Vorgänge filtern")}</h3>
          <CaseFilterGroups
            filters={cases?.available_filters ?? []}
            selected={selectedCaseFilterKey}
            onSelect={setCaseFilter}
          />
          <CaseFilterForm
            context={caseFilterContext}
            logId={activeLog?.log_id ?? null}
            onApply={applyCaseFilterContext}
          />
        </div>
        {casesStatus === "loading" && <p className="muted">{tr("Loading items...", "Vorgänge werden geladen...")}</p>}
        {casesError && <ErrorMessage message={casesError} />}
        <section className="case-filter-summary">
          <h3>{selectedFilter?.label ?? (selectedCaseFilterKey === "custom" ? tr("Custom filter", "Benutzerdefinierter Filter") : tr("All items", "Alle Vorgänge"))}</h3>
          <strong>{(cases?.filtered_cases ?? 0).toLocaleString()}</strong>
          <p className="muted">{tr("matching items from", "passende Vorgänge von")} {(cases?.total_cases ?? 0).toLocaleString(localeTag())} {tr("total items", "Vorgängen insgesamt")}</p>
          {selectedFilter && <p>{selectedFilter.description}</p>}
          <ActiveFilterSummary context={caseFilterContext} />
          {casesStatus === "loaded" && cases?.filtered_cases === 0 && (
            <p className="empty-guidance">{tr("No items match these filters. Widen the date or duration range, or clear one condition.", "Keine Vorgänge entsprechen diesen Filtern. Erweitern Sie den Datums- oder Dauerbereich oder entfernen Sie eine Bedingung.")}</p>
          )}
        </section>
      </section>
      <section className="panel case-detail">
        <div className="page-toolbar">
          <div>
            <h3>{selectedFilter?.label ?? (selectedCaseFilterKey === "custom" ? tr("Custom filter", "Benutzerdefinierter Filter") : tr("All items", "Alle Vorgänge"))} {tr("process map", "Prozesskarte")}</h3>
            <p className="muted">{tr("This map reflects the selected item filter.", "Diese Karte berücksichtigt den ausgewählten Vorgangsfilter.")}</p>
          </div>
          <div className="segmented">
            <MetricToggle metric="frequency" active={processMapMetric} onSelect={setProcessMapMetric} />
            <MetricToggle metric="performance" active={processMapMetric} onSelect={setProcessMapMetric} />
          </div>
          <label className="inline-slider">
            Paths <strong>{selectedVisiblePaths}</strong>
            <input
              max={maxPaths}
              min={1}
              onChange={(event) => setVisiblePaths(Number(event.target.value))}
              type="range"
              value={selectedVisiblePaths}
            />
          </label>
        </div>
        {processMapError && <ErrorMessage message={processMapError} onRetry={retryProcessMap} />}
        <div className="case-map">
          {processMapStatus === "loading" && <MapLoadingOverlay label={tr("Updating filtered map...", "Gefilterte Karte wird aktualisiert...")} />}
          {uiMap.nodes.length ? (
            <ReactFlow
              edges={uiMap.flowEdges}
              key={`${JSON.stringify(processMap?.filter_context)}-${processMapMetric}-${selectedVisiblePaths}-${uiMap.nodes.length}-${uiMap.flowEdges.length}`}
              fitView
              fitViewOptions={{ maxZoom: 1.3, minZoom: 0.04, padding: 0.03 }}
              minZoom={0.04}
              nodes={uiMap.nodes}
              nodesConnectable={false}
              nodesDraggable={false}
              edgeTypes={edgeTypes}
              nodeTypes={nodeTypes}
              proOptions={{ hideAttribution: true }}
            >
              <Background />
              <Controls />
            </ReactFlow>
        ) : (
            <p className="muted">{tr("No process map available for this filter.", "Für diesen Filter ist keine Prozesskarte verfügbar.")}</p>
          )}
        </div>
      </section>
    </div>
  );
}

function CaseFilterForm({
  context,
  logId,
  onApply,
}: {
  context: CaseFilterContext;
  logId: string | null;
  onApply: (context: CaseFilterContext) => Promise<void>;
}) {
  const [metadata, setMetadata] = useState<CaseFilterMetadataResponse | null>(null);
  const [metadataError, setMetadataError] = useState("");
  const [draft, setDraft] = useState({
    startTime: context.start_time ?? "",
    endTime: context.end_time ?? "",
    variant: context.variant ?? "",
    activity: context.activity ?? "",
    minHours: context.min_duration_seconds ? String(context.min_duration_seconds / 3600) : "",
    maxHours: context.max_duration_seconds ? String(context.max_duration_seconds / 3600) : "",
    attributeColumn: context.attribute_column ?? "",
    attributeValue: context.attribute_value ?? "",
  });

  useEffect(() => {
    if (!logId) return;
    getCaseFilterOptions(logId, draft.attributeColumn || undefined)
      .then(setMetadata)
      .catch((error) => setMetadataError(error instanceof Error ? error.message : "Could not load filter choices."));
  }, [logId, draft.attributeColumn]);

  const timeMin = toDateTimeInput(metadata?.time_start);
  const timeMax = toDateTimeInput(metadata?.time_end);
  const durationMinHours = secondsToHours(metadata?.duration_min_seconds);
  const durationMaxHours = secondsToHours(metadata?.duration_max_seconds);
  const invalidTimeRange = Boolean(draft.startTime && draft.endTime && draft.startTime > draft.endTime);
  const invalidDurationRange = Boolean(
    draft.minHours && draft.maxHours && Number(draft.minHours) > Number(draft.maxHours),
  );
  const invalidAttribute = Boolean(draft.attributeColumn && !draft.attributeValue);
  const invalid = invalidTimeRange || invalidDurationRange || invalidAttribute;

  function apply() {
    void onApply({
      start_time: draft.startTime || null,
      end_time: draft.endTime || null,
      variant: draft.variant || null,
      activity: draft.activity || null,
      min_duration_seconds: draft.minHours ? Number(draft.minHours) * 3600 : null,
      max_duration_seconds: draft.maxHours ? Number(draft.maxHours) * 3600 : null,
      attribute_column: draft.attributeColumn || null,
      attribute_value: draft.attributeValue || null,
    });
  }

  function clear() {
    setDraft({
      startTime: "",
      endTime: "",
      variant: "",
      activity: "",
      minHours: "",
      maxHours: "",
      attributeColumn: "",
      attributeValue: "",
    });
    void onApply({ preset: "all" });
  }

  return (
    <details className="advanced-case-filters">
      <summary>{tr("More filters", "Weitere Filter")}</summary>
      <p className="filter-help">{tr("Choices and limits come from this work file.", "Auswahl und Grenzen stammen aus dieser Arbeitsdatei.")}</p>
      {metadataError && <ErrorMessage message={metadataError} />}
      <div className="case-filter-fields">
        <label>{tr("From", "Von")}<input max={timeMax} min={timeMin} type="datetime-local" value={draft.startTime} onChange={(event) => setDraft({ ...draft, startTime: event.target.value })} /></label>
        <label>{tr("To", "Bis")}<input max={timeMax} min={timeMin} type="datetime-local" value={draft.endTime} onChange={(event) => setDraft({ ...draft, endTime: event.target.value })} /></label>
        <label>{tr("Activity", "Aktivität")}<select value={draft.activity} onChange={(event) => setDraft({ ...draft, activity: event.target.value })}><option value="">{tr("Any activity", "Beliebige Aktivität")}</option>{metadata?.activities.map((item) => <option key={item.value} value={item.value}>{item.value} ({item.case_count})</option>)}</select></label>
        <label>{tr("Variant", "Variante")}<select value={draft.variant} onChange={(event) => setDraft({ ...draft, variant: event.target.value })}><option value="">{tr("Any execution path", "Beliebiger Ablaufpfad")}</option>{metadata?.variants.map((item) => <option key={item.value} value={item.value}>{shortVariant(item.value)} ({item.case_count})</option>)}</select></label>
        <label>{tr("Minimum duration (hours)", "Mindestdauer (Stunden)")}<input max={durationMaxHours} min={durationMinHours} step="0.1" type="number" value={draft.minHours} onChange={(event) => setDraft({ ...draft, minHours: event.target.value })} /></label>
        <label>{tr("Maximum duration (hours)", "Höchstdauer (Stunden)")}<input max={durationMaxHours} min={durationMinHours} step="0.1" type="number" value={draft.maxHours} onChange={(event) => setDraft({ ...draft, maxHours: event.target.value })} /></label>
        <label>{tr("Attribute", "Attribut")}<select value={draft.attributeColumn} onChange={(event) => setDraft({ ...draft, attributeColumn: event.target.value, attributeValue: "" })}><option value="">{tr("No attribute", "Kein Attribut")}</option>{metadata?.attribute_columns.map((column) => <option key={column}>{column}</option>)}</select></label>
        <label>{tr("Attribute value", "Attributwert")}<select disabled={!draft.attributeColumn} value={draft.attributeValue} onChange={(event) => setDraft({ ...draft, attributeValue: event.target.value })}><option value="">{tr("Choose a value", "Wert auswählen")}</option>{metadata?.attribute_values.map((item) => <option key={item.value} value={item.value}>{item.value} ({item.case_count})</option>)}</select></label>
      </div>
      <div className="filter-presets">
        <button onClick={() => setDraft({ ...draft, startTime: timeMin, endTime: timeMax })} type="button">{tr("All records", "Alle Einträge")}</button>
        {metadata?.duration_p50_seconds != null && <button onClick={() => setDraft({ ...draft, minHours: secondsToHours(metadata.duration_p50_seconds) })} type="button">{tr("At least median", "Mindestens Median")}</button>}
        {metadata?.duration_p80_seconds != null && <button onClick={() => setDraft({ ...draft, minHours: secondsToHours(metadata.duration_p80_seconds) })} type="button">{tr("Slowest 20%", "Langsamste 20 %")}</button>}
        {metadata?.duration_p95_seconds != null && <button onClick={() => setDraft({ ...draft, minHours: secondsToHours(metadata.duration_p95_seconds) })} type="button">{tr("Slowest 5%", "Langsamste 5 %")}</button>}
      </div>
      {invalid && <p className="filter-validation">{tr("Check the selected range and complete the attribute value.", "Prüfen Sie den ausgewählten Bereich und ergänzen Sie den Attributwert.")}</p>}
      <div className="filter-actions">
        <button className="primary-button" disabled={invalid} onClick={apply} type="button">{tr("Apply filters", "Filter anwenden")}</button>
        <button onClick={clear} type="button">{tr("Clear", "Zurücksetzen")}</button>
      </div>
    </details>
  );
}

export function ActiveFilterSummary({ context }: { context: CaseFilterContext }) {
  const labels = [
    context.start_time && `From ${formatShortDateTime(context.start_time)}`,
    context.end_time && `To ${formatShortDateTime(context.end_time)}`,
    context.activity && `Activity: ${context.activity}`,
    context.variant && `Variant: ${shortVariant(context.variant)}`,
    context.min_duration_seconds != null && `Min ${formatSeconds(context.min_duration_seconds)}`,
    context.max_duration_seconds != null && `Max ${formatSeconds(context.max_duration_seconds)}`,
    context.attribute_column && context.attribute_value && `${context.attribute_column}: ${context.attribute_value}`,
  ].filter(Boolean) as string[];
  return labels.length ? <div className="active-filter-chips">{labels.map((label) => <span key={label}>{label}</span>)}</div> : null;
}

function toDateTimeInput(value?: string | null): string {
  return value ? value.slice(0, 16) : "";
}

function secondsToHours(value?: number | null): string {
  return value == null ? "" : String(Math.round(value / 360) / 10);
}

function shortVariant(value: string): string {
  return value.length > 62 ? `${value.slice(0, 59)}...` : value;
}
