import { Background, Controls, ReactFlow } from "@xyflow/react";
import { useEffect, useMemo, useState } from "react";

import { adaptProcessMap } from "../adapters/processMapAdapter";
import { formatSeconds } from "../adapters/profileAdapter";
import { getSourceRow } from "../api/logs";
import { localeTag, tr } from "../locale";
import { edgeTypes, nodeTypes, ProcessMapViewportBridge } from "../features/process-map/ProcessMapGraph";
import type { SourceRowResponse } from "../types/api";
import { ActiveFilterSummary, CaseFilterForm } from "./CaseFilters";
import { useWorkbench } from "./WorkbenchProvider";
import {
  CaseFilterGroups,
  ErrorMessage,
  formatShortDateTime,
  MapLoadingOverlay,
  MetricToggle,
  PageIntro,
} from "./WorkbenchUi";
import type { StoryDestinationContext } from "./workbenchTypes";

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
        {casesStatus === "loading" && <p className="muted">{tr("Loading items…", "Vorgänge werden geladen…")}</p>}
        {casesError && <ErrorMessage message={casesError} />}
        <section className="case-filter-summary">
          <h3>{selectedFilter?.label ?? (selectedCaseFilterKey === "custom" ? tr("Custom filter", "Benutzerdefinierter Filter") : tr("All items", "Alle Vorgänge"))}</h3>
          <strong>{(cases?.filtered_cases ?? 0).toLocaleString(localeTag())}</strong>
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
          {processMapStatus === "loading" && <MapLoadingOverlay label={tr("Updating filtered map…", "Gefilterte Karte wird aktualisiert…")} />}
          {uiMap.nodes.length ? (
            <ReactFlow
              edges={uiMap.flowEdges}
              key={`${JSON.stringify(processMap?.filter_context)}-${processMapMetric}-${selectedVisiblePaths}-${uiMap.nodes.length}-${uiMap.flowEdges.length}`}
              fitView
              fitViewOptions={{ maxZoom: 1.3, minZoom: 0.6, padding: 0.08 }}
              minZoom={0.6}
              nodes={uiMap.nodes}
              nodesConnectable={false}
              nodesDraggable={false}
              edgeTypes={edgeTypes}
              nodeTypes={nodeTypes}
              proOptions={{ hideAttribution: true }}
            >
              <ProcessMapViewportBridge />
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
