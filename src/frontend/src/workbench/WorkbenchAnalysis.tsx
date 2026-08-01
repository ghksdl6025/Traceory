import { useEffect, useMemo, useRef, useState, type DragEvent, type FocusEvent, type MouseEvent, type ReactNode } from "react";
import {
  Background,
  BaseEdge,
  Controls,
  EdgeLabelRenderer,
  getSmoothStepPath,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type EdgeProps,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";import {
  ArrowUp,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Database,
  FilePlus2,
  FileText,
  FolderOpen,
  LoaderCircle,
  RotateCcw,
  Save,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { artifactUrl } from "../api/artifacts";
import { getCaseFilterOptions } from "../api/cases";
import { errorMessage } from "../api/client";
import { getHealth, type HealthResponse } from "../api/health";
import {
  buildJourney,
  applyJourneyRecipe,
  confirmJourneySteps,
  confirmJourneyRelationship,
  createJourney,
  getJourneyStepSuggestions,
  getJourneyRecipeOptions,
  getProcessAssistance,
  getProcessDraft,
  getRelationshipSuggestions,
  markJourneyInvestigationReviewed,
  previewJourneySteps,
  saveJourneyRecipe,
  undoJourney,
} from "../api/journeys";
import { getMilestonePreview, uploadLog } from "../api/logs";
import {
  clearRuntimeArtifacts,
  clearStorageCaches,
  checkForUpdate,
  getAppSettings,
  getStorageStatus,
  getUpdateProgress,
  installDownloadedUpdate,
  startUpdateDownload,
  updateAppSettings,
  type AppSettings,
  type StorageAreaStatus,
  type UpdateInfo,
  type UpdateProgress,
} from "../api/settings";
import { compareVariants } from "../api/variants";
import { deleteDocument, listDocuments, uploadDocument, type DocumentRecord } from "../api/documents";
import { artifactRows, formatBytes } from "../adapters/artifactAdapter";
import { adaptProcessMap, type WorkbenchFlowNode, type WorkbenchMapEdgeData } from "../adapters/processMapAdapter";
import { adaptProfile, formatSeconds } from "../adapters/profileAdapter";
import { runStatusLabel } from "../adapters/runAdapter";
import { getAppLocale, localeTag, setAppLocale, tr, type AppLocale } from "../locale";
import type {
  CaseFilterContext,
  CaseFilterMetadataResponse,
  CaseFilterOption,
  LogColumnMapping,
  LogInputDiagnosis,
  LogProfileResponse,
  LogUploadResponse,
  MilestonePreviewRequest,
  MilestonePreviewResponse,
  ProcessMapMetric,
  JourneyRecord,
  JourneyRecipeCompatibility,
  ProcessAssistanceResponse,
  ProcessDraftResponse,
  JourneyStep,
  JourneyStepPreviewResponse,
  RelationshipSuggestionsResponse,
  VariantListResponse,
  VariantComparisonResponse,
  VariantSummary,
} from "../types/api";
import { OnboardingGuide } from "./OnboardingGuide";
import { useWorkbench } from "./WorkbenchProvider";
import { type ScreenId } from "./workbenchTypes";

import {
  CaseFilterGroups, Collapsible, ErrorMessage, LoadingMetric, LoadingPanel,
  MapLoadingOverlay, Metric, MetricToggle, OverviewTabs, PageIntro, Step, Table,
  TransitionList, VariantComparisonPanel, VariantTable, edgeTypes,
  formatShortDateTime, nodeTypes,
} from "./WorkbenchUi";

export function MapScreen() {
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
  const uiMap = useMemo(
    () => adaptProcessMap(processMap, processMapMetric, topVariantPaths, variants),
    [processMap, processMapMetric, topVariantPaths, variants],
  );
  const maxVariantPaths = Math.max(1, Math.min(50, variants?.variants.length ?? processMap?.edges.length ?? 1));
  const loadingProfile = profileStatus === "loading";
  const loadingMap = processMapStatus === "loading" || Boolean(activeLog && !processMap && !processMapError);
  const loadingContext = processContextStatus === "loading";

  useEffect(() => {
    setProcessContextDraft(activeLog?.process_context?.summary ?? "");
  }, [activeLog?.log_id, activeLog?.process_context?.summary]);

  return (
    <div className="map-layout">
      <section className="center-panel">
        <PageIntro title={tr("Overview", "Übersicht")} description={tr("Understand the process flow, context, and core performance evidence.", "Verstehen Sie Prozessablauf, Kontext und zentrale Leistungskennzahlen.")} />
        <OverviewTabs active="map" onChange={setScreen} />
        {activeLog && (
          <section className="process-context-card">
            <div className="process-context-heading">
              <div>
                <p className="eyebrow">{tr("PROCESS SUMMARY", "PROZESSÜBERSICHT")}</p>
                <h3>{tr("What this log shows", "Was dieses Log zeigt")}</h3>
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
              <LoadingPanel title={tr("Asking AI...", "KI wird gefragt...")} text={tr("Inspecting activity names and log metadata.", "Aktivitätsnamen und Log-Metadaten werden geprüft.")} />
            ) : (
              <p className="process-context-summary">
                {activeLog.process_context?.summary
                  ?? (uiProfile
                    ? tr(
                        `We found ${uiProfile.activityCount} activities across ${uiProfile.caseCount} cases. AI can add a plain-language process description.`,
                        `Wir haben ${uiProfile.activityCount} Aktivitäten in ${uiProfile.caseCount} Fällen gefunden. Die KI kann eine verständliche Prozessbeschreibung ergänzen.`,
                      )
                    : tr("The process summary will appear after the log is ready.", "Die Prozessübersicht erscheint, sobald das Log bereit ist."))}
              </p>
            )}
            {uiProfile && (
              <div className="process-summary-facts">
                <div><span>{tr("Cases analyzed", "Analysierte Fälle")}</span><strong>{uiProfile.caseCount}</strong></div>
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
              key={`${processMap?.selected_filter_key ?? "all"}-${processMapMetric}-${Math.min(topVariantPaths, maxVariantPaths)}-${uiMap.nodes.length}-${uiMap.flowEdges.length}`}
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
          ) : !loadingMap && (
            <p className="empty-state">{tr("No process map data available.", "Keine Prozesskartendaten verfügbar.")}</p>
          )}
        </div>
      </section>
      <aside className="right-panel inspector-panel">
        <h2>{tr("Inspector", "Details")}</h2>
        {loadingProfile ? <LoadingMetric label={tr("Cases", "Fälle")} /> : <Metric label={tr("Cases", "Fälle")} value={uiProfile?.caseCount ?? tr("Not available", "Nicht verfügbar")} />}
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
  if (!uiProfile) return <section className="panel">{tr("Upload an event log to view statistics.", "Laden Sie ein Event Log hoch, um Kennzahlen anzuzeigen.")}</section>;

  return (
    <div className="screen-grid">
      <div>
        <PageIntro title={tr("Overview", "Übersicht")} description={tr("Review the core process measures and most common execution paths.", "Prüfen Sie zentrale Prozesskennzahlen und die häufigsten Ablaufpfade.")} />
        <OverviewTabs active="statistics" onChange={setScreen} />
      </div>
      <section className="panel kpi-grid">
        <Metric className="primary-kpi" label={tr("Cases", "Fälle")} value={uiProfile.caseCount} />
        <Metric className="primary-kpi" label="Events" value={uiProfile.eventCount} />
        <Metric className="primary-kpi" label={tr("Activities", "Aktivitäten")} value={uiProfile.activityCount} />
        <Metric className="primary-kpi time-range-kpi" label={tr("Time range", "Zeitraum")} value={uiProfile.timeRange} />
        <Metric className="primary-kpi" label={tr("Avg duration", "Ø Dauer")} value={uiProfile.averageDuration} />
        <Metric className="primary-kpi" label={tr("Median duration", "Median-Dauer")} value={uiProfile.medianDuration} />
      </section>
      {calculatedKpis.length > 0 && (
        <section className="panel domain-kpi-panel">
          <h3>{"\u2605"} {tr("Agent-suggested domain KPIs", "Vom Agenten vorgeschlagene Domänen-KPIs")}</h3>
          <p className="muted">{tr("Calculated when the current event log has enough matching evidence. Hover a card to see the calculation reference.", "Werden berechnet, wenn das Event Log genügend passende Evidenz enthält. Bewegen Sie den Mauszeiger über eine Karte, um die Berechnungsgrundlage zu sehen.")}</p>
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
          <Table title="" columns={[tr("Sequence", "Sequenz"), tr("Cases", "Fälle")]} rows={uiProfile.topVariants.slice(0, 5)} />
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

export function CasesScreen() {
  const {
    cases,
    casesStatus,
    casesError,
    selectedCaseFilterKey,
    caseFilterContext,
    setCaseFilter,
    applyCaseFilterContext,
    profile,
    activeLog,
    processMap,
    processMapMetric,
    processMapStatus,
    processMapError,
    setProcessMapMetric,
    retryProcessMap,
  } = useWorkbench();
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

  return (
    <div className="cases-layout">
      <section className="panel table-panel">
        <PageIntro title={tr("Cases", "Fälle")} description={tr("Filter case groups and inspect the filtered process map.", "Filtern Sie Fallgruppen und untersuchen Sie die gefilterte Prozesskarte.")} />
        <div className="case-filter-card">
          <h3>{tr("Filter cases", "Fälle filtern")}</h3>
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
        {casesStatus === "loading" && <p className="muted">{tr("Loading cases...", "Fälle werden geladen...")}</p>}
        {casesError && <ErrorMessage message={casesError} />}
        <section className="case-filter-summary">
          <h3>{selectedFilter?.label ?? (selectedCaseFilterKey === "custom" ? tr("Custom filter", "Benutzerdefinierter Filter") : tr("All cases", "Alle Fälle"))}</h3>
          <strong>{(cases?.filtered_cases ?? 0).toLocaleString()}</strong>
          <p className="muted">{tr("matching cases from", "passende Fälle von")} {(cases?.total_cases ?? 0).toLocaleString(localeTag())} {tr("total cases", "Fällen insgesamt")}</p>
          {selectedFilter && <p>{selectedFilter.description}</p>}
          <ActiveFilterSummary context={caseFilterContext} />
          {casesStatus === "loaded" && cases?.filtered_cases === 0 && (
            <p className="empty-guidance">{tr("No cases match these filters. Widen the date or duration range, or clear one condition.", "Keine Fälle entsprechen diesen Filtern. Erweitern Sie den Datums- oder Dauerbereich oder entfernen Sie eine Bedingung.")}</p>
          )}
        </section>
      </section>
      <section className="panel case-detail">
        <div className="page-toolbar">
          <div>
            <h3>{selectedFilter?.label ?? (selectedCaseFilterKey === "custom" ? tr("Custom filter", "Benutzerdefinierter Filter") : tr("All cases", "Alle Fälle"))} {tr("process map", "Prozesskarte")}</h3>
            <p className="muted">{tr("This map reflects the selected case filter.", "Diese Karte berücksichtigt den ausgewählten Fallfilter.")}</p>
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
      <p className="filter-help">{tr("Choices and limits come from this event log.", "Auswahl und Grenzen stammen aus diesem Event Log.")}</p>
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
        <button onClick={() => setDraft({ ...draft, startTime: timeMin, endTime: timeMax })} type="button">{tr("Entire log", "Gesamtes Log")}</button>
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
