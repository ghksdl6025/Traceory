import { useEffect, useRef, useState, type DragEvent } from "react";
import { confirmLogStructure, getMilestonePreview } from "../api/logs";
import { tr } from "../locale";
import type {
  LogColumnMapping,
  LogUploadResponse,
  MilestonePreviewRequest,
  MilestonePreviewResponse,
} from "../types/api";
import { useWorkbench } from "./WorkbenchProvider";

import { ProcessFirstJourneyBuilder } from "./JourneyBuilder";

import {
  defaultMilestoneName,
  delimiterLabel,
  emptyMapping,
  ErrorMessage,
  formatShortDateTime,
  fourWordContext,
  inputTypeLabel,
  MappingSelect,
  PageIntro,
  PreviewTable,
  readUiError,
  roleForUploadColumn,
  SourceProfileSummary,
} from "./WorkbenchUi";

export function ImportScreen() {
  const [mode, setMode] = useState<"event_log" | "journey">("event_log");
  return (
    <section className="import-mode-shell">
      <div className="import-mode-picker" role="tablist" aria-label={tr("Import mode", "Importmodus")}>
        <button
          aria-selected={mode === "event_log"}
          className={mode === "event_log" ? "active" : "ghost"}
          onClick={() => setMode("event_log")}
          role="tab"
          type="button"
        >
          {tr("Analyze an event log", "Event Log analysieren")}
        </button>
        <button
          aria-selected={mode === "journey"}
          className={mode === "journey" ? "active" : "ghost"}
          onClick={() => setMode("journey")}
          role="tab"
          type="button"
        >
          {tr("Build from business files", "Aus Geschäftsdaten erstellen")}
        </button>
      </div>
      {mode === "journey" ? <ProcessFirstJourneyBuilder /> : <SingleLogImportScreen />}
    </section>
  );
}

function humanizeDataType(dataType: string): string {
  if (dataType === "datetime") return tr("Date and time", "Datum und Uhrzeit");
  if (dataType === "number") return tr("Number", "Zahl");
  if (dataType === "boolean") return tr("Yes / no", "Ja / Nein");
  if (dataType === "empty") return tr("Empty", "Leer");
  return tr("Text", "Text");
}
function SingleLogImportScreen() {
  const {
    activeLog,
    uploadEventLog,
    uploadStatus,
    uploadError,
    preview,
    previewStatus,
    previewError,
    mappingStatus,
    mappingError,
    confirmColumnMapping,
    confirmMilestoneConversion,
    openUploadedLog,
    profile,
  } = useWorkbench();
  const [file, setFile] = useState<File | null>(null);
  const [mapping, setMapping] = useState<LogColumnMapping>(emptyMapping);
  const [milestonePreview, setMilestonePreview] = useState<MilestonePreviewResponse | null>(null);
  const [milestonePreviewStatus, setMilestonePreviewStatus] = useState<"idle" | "loading" | "loaded" | "error">("idle");
  const [milestonePreviewError, setMilestonePreviewError] = useState("");
  const [milestoneCaseColumn, setMilestoneCaseColumn] = useState("");
  const [milestoneColumns, setMilestoneColumns] = useState<string[]>([]);
  const [milestoneActivityNames, setMilestoneActivityNames] = useState<Record<string, string>>({});
  const [activeImportStep, setActiveImportStep] = useState(1);
  const [headerMode, setHeaderMode] = useState<"first_row_is_names" | "all_rows_are_data">("all_rows_are_data");
  const [columnLabels, setColumnLabels] = useState<string[]>([]);
  const [structureError, setStructureError] = useState("");
  const [savingStructure, setSavingStructure] = useState(false);
  const stepTrackRef = useRef<HTMLDivElement | null>(null);
  const mappingRef = useRef<HTMLElement | null>(null);
  const uploading = uploadStatus === "loading";
  const savingMapping = mappingStatus === "loading";
  const previewColumns = preview?.columns ?? activeLog?.columns ?? [];
  const canConfirmMapping = Boolean(mapping.case_id_column && mapping.activity_column && mapping.timestamp_column);
  const isMilestoneTable = profile?.input_diagnosis.input_type === "milestone_table";
  const milestoneRequest: MilestonePreviewRequest = {
    case_id_column: milestoneCaseColumn || null,
    milestone_columns: milestoneColumns,
    activity_names: milestoneActivityNames,
  };

  useEffect(() => {
    if (!activeLog) {
      setMapping(emptyMapping);
      setMilestonePreview(null);
      return;
    }
    setMapping({
      case_id_column: activeLog.column_mapping?.case_id_column ?? activeLog.detected_case_column ?? null,
      activity_column: activeLog.column_mapping?.activity_column ?? activeLog.detected_activity_column ?? null,
      timestamp_column: activeLog.column_mapping?.timestamp_column ?? activeLog.detected_timestamp_column ?? null,
      resource_column: activeLog.column_mapping?.resource_column ?? activeLog.detected_resource_column ?? null,
    });
    setHeaderMode(activeLog.header_detected ? "first_row_is_names" : "all_rows_are_data");
    setColumnLabels(activeLog.columns);
  }, [activeLog]);

  async function saveStructure() {
    if (!activeLog) return;
    setSavingStructure(true);
    setStructureError("");
    try {
      await openUploadedLog((await confirmLogStructure(activeLog.log_id, {
        header_mode: headerMode,
        columns: columnLabels,
      })).log_id);
    } catch (error) {
      setStructureError(readUiError(error));
    } finally {
      setSavingStructure(false);
    }
  }

  useEffect(() => {
    if (!isMilestoneTable || !profile) return;
    const saved = activeLog?.milestone_mapping;
    const columns = saved?.milestone_columns?.length
      ? saved.milestone_columns
      : profile.input_diagnosis.candidate_milestone_columns;
    setMilestoneCaseColumn(
      saved?.case_id_column
      ?? profile.input_diagnosis.candidate_case_id_column
      ?? "",
    );
    setMilestoneColumns(columns);
    setMilestoneActivityNames(Object.fromEntries(
      columns.map((column) => [
        column,
        saved?.activity_names?.[column] ?? defaultMilestoneName(column),
      ]),
    ));
    setMilestonePreview(null);
    setMilestonePreviewStatus("idle");
  }, [activeLog?.milestone_mapping, isMilestoneTable, profile?.log_id]);

  async function loadMilestonePreview() {
    if (!activeLog || milestonePreviewStatus === "loading") return;
    setMilestonePreviewStatus("loading");
    setMilestonePreviewError("");
    try {
      setMilestonePreview(await getMilestonePreview(activeLog.log_id, milestoneRequest));
      setMilestonePreviewStatus("loaded");
    } catch (error) {
      setMilestonePreviewStatus("error");
      setMilestonePreviewError(readUiError(error));
    }
  }

  function updateMilestoneSelection(column: string, selected: boolean) {
    setMilestoneColumns((columns) =>
      selected ? [...columns, column] : columns.filter((item) => item !== column),
    );
    setMilestonePreview(null);
  }

  function updateMilestoneName(column: string, name: string) {
    setMilestoneActivityNames((names) => ({ ...names, [column]: name }));
    setMilestonePreview(null);
  }

  useEffect(() => {
    if (activeLog && previewStatus === "loaded") {
      scrollImportStep(3);
    }
  }, [activeLog, previewStatus]);

  async function submitUpload() {
    if (!file || uploading) return;
    await uploadEventLog(file);
  }

  function acceptDroppedFile(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    const dropped = event.dataTransfer.files[0];
    if (dropped) setFile(dropped);
  }

  function setMappingColumn(key: keyof LogColumnMapping, value: string) {
    setMapping((current) => ({ ...current, [key]: value || null }));
  }

  function scrollImportStep(step: number) {
    const track = stepTrackRef.current;
    setActiveImportStep(step);
    if (track) track.scrollTo({ left: (step - 1) * track.clientWidth, behavior: "smooth" });
  }

  function syncImportStep() {
    const track = stepTrackRef.current;
    if (!track) return;
    setActiveImportStep(Math.round(track.scrollLeft / track.clientWidth) + 1);
  }

  return (
    <section className="import-screen">
      <div className="hero-copy">
        <h2>{tr("Upload an event log", "Event Log hochladen")}</h2>
        <p>{tr("Start with a local CSV or XLSX file. The backend profiles the log and prepares the process map, cases, and variants.", "Beginnen Sie mit einer lokalen CSV- oder XLSX-Datei. Traceory erstellt daraus Prozesskarte, Fälle und Varianten.")}</p>
      </div>

      <div className="import-step-dots" aria-label={tr("Import steps", "Importschritte")}>
        {[1, 2, 3].map((step) => (
          <button
            aria-label={tr(`Go to import step ${step}`, `Zu Importschritt ${step}`)}
            className={activeImportStep === step ? "active" : ""}
            key={step}
            onClick={() => scrollImportStep(step)}
            type="button"
          />
        ))}
      </div>

      <div className="import-step-track" onScroll={syncImportStep} ref={stepTrackRef}>
        <section className="import-step">
          <section className="panel upload-panel">
            <p className="eyebrow">{tr("Step 1", "Schritt 1")}</p>
            <h3>{tr("Choose a CSV or XLSX file", "CSV- oder XLSX-Datei auswählen")}</h3>
            <label
              className="drop-target"
              onDragOver={(event) => event.preventDefault()}
              onDrop={acceptDroppedFile}
            >
              <strong>{file ? file.name : tr("Drop CSV or XLSX here", "CSV oder XLSX hier ablegen")}</strong>
              <span>{file ? tr("Ready to upload", "Bereit zum Hochladen") : tr("or click to browse your computer", "oder klicken, um eine Datei auszuwählen")}</span>
              <input
                accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                disabled={uploading}
                onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                type="file"
              />
            </label>
            <button disabled={!file || uploading} onClick={submitUpload} type="button">
              {uploading ? tr("Uploading...", "Wird hochgeladen...") : tr("Upload and profile", "Hochladen und analysieren")}
            </button>
            {uploadError && <ErrorMessage message={uploadError} />}
          </section>
        </section>

        <section className="import-step">
          <section className="panel">
            <p className="eyebrow">{tr("Step 2", "Schritt 2")}</p>
            <h3>{tr("Review detected structure", "Erkannte Struktur prüfen")}</h3>
            {activeLog ? (
              <div className="summary-list">
                <span>{activeLog.original_filename}</span>
                <strong>{activeLog.row_count ?? tr("Unknown", "Unbekannt")} {tr("rows", "Zeilen")}</strong>
                <span>{activeLog.columns.length} {tr("columns", "Spalten")}</span>
                {activeLog.detected_format === "csv" && (
                  <span>
                    {delimiterLabel(activeLog.csv_delimiter)}
                    {" · "}
                    {activeLog.header_detected
                      ? tr("column names found", "Spaltennamen gefunden")
                      : tr("no column names found", "keine Spaltennamen gefunden")}
                  </span>
                )}
                <span>Log-ID {activeLog.log_id}</span>
              </div>
            ) : (
              <p className="muted">{tr("Upload or open an event log to see detected columns and preview rows.", "Laden oder öffnen Sie ein Event Log, um erkannte Spalten und eine Vorschau zu sehen.")}</p>
            )}
            {profile && (
              <>
                <div className={`input-diagnosis ${profile.input_diagnosis.readiness}`}>
                  <strong>{inputTypeLabel(profile.input_diagnosis.input_type)}</strong>
                  <span>{profile.input_diagnosis.message}</span>
                </div>
                <SourceProfileSummary profile={profile.source_profile} />
              </>
            )}
            {activeLog && !activeLog.confirmed_header_mode && !activeLog.header_detected && (
              <section className="panel mapping-panel">
                <h3>{tr("Traceory found no trustworthy column names", "Traceory hat keine verlässlichen Spaltennamen gefunden")}</h3>
                <p className="muted">{tr("Choose whether row 1 is names or data. Your original file stays unchanged.", "Wählen Sie, ob Zeile 1 Namen oder Daten enthält. Die Originaldatei bleibt unverändert.")}</p>
                <label><input checked={headerMode === "first_row_is_names"} name="header-mode" onChange={() => setHeaderMode("first_row_is_names")} type="radio" /> {tr("First row contains names", "Erste Zeile enthält Namen")}</label>
                <label><input checked={headerMode === "all_rows_are_data"} name="header-mode" onChange={() => setHeaderMode("all_rows_are_data")} type="radio" /> {tr("Every row is data", "Jede Zeile enthält Daten")}</label>
                {headerMode === "all_rows_are_data" && columnLabels.map((label, index) => (
                  <label className="mapping-field" key={index}>
                    <span>{tr(`Column ${index + 1} name`, `Name für Spalte ${index + 1}`)}</span>
                    <input onChange={(event) => setColumnLabels((items) => items.map((item, itemIndex) => itemIndex === index ? event.target.value : item))} value={label} />
                  </label>
                ))}
                {structureError && <ErrorMessage message={structureError} />}
                <button disabled={savingStructure || columnLabels.some((label) => !label.trim())} onClick={() => void saveStructure()} type="button">
                  {savingStructure ? tr("Saving and checking...", "Wird gespeichert und geprüft...") : tr("Confirm structure", "Struktur bestätigen")}
                </button>
              </section>
            )}
          </section>
          {previewStatus === "loading" && <section className="panel">{tr("Loading preview...", "Vorschau wird geladen...")}</section>}
          {previewError && <ErrorMessage message={previewError} />}
          {preview && <PreviewTable columns={preview.columns} rows={preview.rows} />}
        </section>

        <div className="import-step">
          {mappingError && <ErrorMessage message={mappingError} />}
          {activeLog ? (
            <>
              {isMilestoneTable ? (
                <>
                  <section className="panel mapping-panel">
                    <div>
                      <p className="eyebrow">{tr("Step 3", "Schritt 3")}</p>
                      <h3>{tr("Preview generated events", "Erzeugte Ereignisse prüfen")}</h3>
                      <p className="muted">
                        {tr(
                          "Traceory will turn each non-empty milestone date into an event. This preview does not change the source file.",
                          "Traceory wandelt jeden ausgefüllten Meilenstein in ein Ereignis um. Diese Vorschau ändert die Quelldatei nicht.",
                        )}
                      </p>
                    </div>
                    <div className="milestone-summary">
                      <label className="mapping-field">
                        <span>{tr("Business object ID", "Geschäftsobjekt-ID")}</span>
                        <select
                          value={milestoneCaseColumn}
                          onChange={(event) => {
                            setMilestoneCaseColumn(event.target.value);
                            setMilestonePreview(null);
                          }}
                        >
                          <option value="">{tr("Select column", "Spalte auswählen")}</option>
                          {previewColumns.map((column) => <option key={column} value={column}>{column}</option>)}
                        </select>
                      </label>
                      <strong>{tr("Milestone events", "Meilensteinereignisse")}</strong>
                      <div className="milestone-fields">
                        {profile.input_diagnosis.candidate_milestone_columns.map((column) => (
                          <label key={column}>
                            <input
                              checked={milestoneColumns.includes(column)}
                              onChange={(event) => updateMilestoneSelection(column, event.target.checked)}
                              type="checkbox"
                            />
                            <span>{column}</span>
                            <input
                              aria-label={`${column} activity name`}
                              disabled={!milestoneColumns.includes(column)}
                              onChange={(event) => updateMilestoneName(column, event.target.value)}
                              value={milestoneActivityNames[column] ?? ""}
                            />
                          </label>
                        ))}
                      </div>
                    </div>
                    <button
                      disabled={
                        milestonePreviewStatus === "loading"
                        || !milestoneCaseColumn
                        || milestoneColumns.length < 2
                      }
                      onClick={() => void loadMilestonePreview()}
                      type="button"
                    >
                      {milestonePreviewStatus === "loading"
                        ? tr("Preparing preview...", "Vorschau wird erstellt...")
                        : tr("Preview candidate events", "Ereignisvorschau öffnen")}
                    </button>
                  </section>
                  {milestonePreviewError && <ErrorMessage message={milestonePreviewError} />}
                  {milestonePreview && (
                    <>
                      <section className="panel milestone-result">
                        <strong>{milestonePreview.case_count.toLocaleString()} {tr("objects", "Objekte")} · {milestonePreview.event_count.toLocaleString()} {tr("generated events", "erzeugte Ereignisse")}</strong>
                        {milestonePreview.warnings.length > 0 && (
                          <ul>
                            {milestonePreview.warnings.map((warning) => (
                              <li key={`${warning.code}-${warning.column ?? ""}`}>{warning.message}</li>
                            ))}
                          </ul>
                        )}
                      </section>
                      <PreviewTable
                        columns={["Case ID", "Activity", "Timestamp", "Source row", "Source column"]}
                        rows={milestonePreview.preview_events.map((event) => ({
                          "Case ID": event.case_id,
                          Activity: event.activity,
                          Timestamp: event.timestamp,
                          "Source row": event.source_row_number,
                          "Source column": event.source_column,
                        }))}
                      />
                      <button
                        disabled={savingMapping}
                        onClick={() => void confirmMilestoneConversion(milestoneRequest)}
                        type="button"
                      >
                        {savingMapping
                          ? tr("Building workbench...", "Arbeitsbereich wird erstellt...")
                          : tr("Confirm and build workbench", "Bestätigen und Arbeitsbereich erstellen")}
                      </button>
                    </>
                  )}
                </>
              ) : (
                <>
                  <section className="mapping-review" ref={mappingRef}>
                    <section className="panel mapping-panel">
                      <div>
                        <p className="eyebrow">{tr("Step 3", "Schritt 3")}</p>
                        <h3>{tr("Confirm event-log columns", "Event-Log-Spalten bestätigen")}</h3>
                        <p className="muted">
                          {tr("Choose the columns that identify each case, its activity, and when it happened.", "Wählen Sie die Spalten für Fall, Aktivität und Zeitpunkt aus.")}
                        </p>
                      </div>
                      <div className="mapping-grid">
                        <MappingSelect columns={previewColumns} label={tr("Case ID", "Fall-ID")} required value={mapping.case_id_column} onChange={(value) => setMappingColumn("case_id_column", value)} />
                        <MappingSelect columns={previewColumns} label={tr("Activity", "Aktivität")} required value={mapping.activity_column} onChange={(value) => setMappingColumn("activity_column", value)} />
                        <MappingSelect columns={previewColumns} label={tr("Timestamp", "Zeitstempel")} required value={mapping.timestamp_column} onChange={(value) => setMappingColumn("timestamp_column", value)} />
                        <MappingSelect columns={previewColumns} label={tr("Resource", "Ressource")} value={mapping.resource_column} onChange={(value) => setMappingColumn("resource_column", value)} />
                      </div>
                    </section>
                    <section className="panel column-evidence-panel">
                      <div className="column-evidence-heading">
                        <div>
                          <h3>{tr("Check the detected columns", "Erkannte Spalten prüfen")}</h3>
                          <p className="muted">{tr("Review the suggested use and sample values before continuing.", "Prüfen Sie Vorschlag und Beispielwerte, bevor Sie fortfahren.")}</p>
                        </div>
                        <span>{activeLog.columns.length} {tr("columns", "Spalten")}</span>
                      </div>
                      <div className="column-evidence-grid">
                        {activeLog.columns.map((column) => {
                          const field = profile?.source_profile.fields.find((item) => item.name === column);
                          const selected = Object.values(mapping).includes(column);
                          return (
                            <article className={`column-evidence-card${selected ? " selected" : ""}`} key={column}>
                              <div className="column-evidence-card-heading">
                                <strong>{column}</strong>
                                <span className="role-pill">{roleForUploadColumn(column, activeLog, mapping)}</span>
                              </div>
                              <span className="column-data-type">{field ? humanizeDataType(field.data_type) : tr("Not profiled", "Nicht profiliert")}</span>
                              <div className="column-examples">
                                <small>{tr("Example values", "Beispielwerte")}</small>
                                <span>{field?.examples.length ? field.examples.slice(0, 2).join(" · ") : tr("No example available", "Kein Beispiel verfügbar")}</span>
                              </div>
                            </article>
                          );
                        })}
                      </div>
                    </section>
                    <button className="mapping-submit" disabled={!canConfirmMapping || savingMapping} onClick={() => void confirmColumnMapping(mapping)} type="button">
                      {savingMapping ? tr("Opening map...", "Karte wird geöffnet...") : tr("Confirm mapping and build workbench", "Zuordnung bestätigen und Arbeitsbereich erstellen")}
                    </button>
                  </section>
                  {profile && (
                    <section className="panel">
                      <h3>{tr("Validation", "Validierung")}</h3>
                      {profile.validation_issues.length ? (
                        <ul>{profile.validation_issues.map((issue) => <li key={issue.code + issue.message}>{issue.severity}: {issue.message}</li>)}</ul>
                      ) : (
                        <p className="muted">{tr("No validation issues reported.", "Keine Validierungsprobleme gefunden.")}</p>
                      )}
                    </section>
                  )}
                </>
              )}
            </>
          ) : (
            <section className="panel">
              <p className="eyebrow">{tr("Step 3", "Schritt 3")}</p>
              <h3>{tr("Confirm event-log columns", "Event-Log-Spalten bestätigen")}</h3>
              <p className="muted">{tr("Upload or open a saved log first.", "Laden oder öffnen Sie zuerst ein gespeichertes Log.")}</p>
            </section>
          )}
        </div>
      </div>
    </section>
  );
}

export function LogsScreen() {
  const {
    activeLog,
    recentLogs,
    recentLogsStatus,
    recentLogsError,
    loadRecentLogs,
    openUploadedLog,
    deleteUploadedLog,
  } = useWorkbench();
  const groupedLogs = groupLogsByFilename(recentLogs);

  async function deleteGroup(group: LogGroup) {
    if (!window.confirm(tr(`Delete ${group.logs.length} saved upload(s) for ${group.filename}?`, `${group.logs.length} gespeicherte Upload(s) für ${group.filename} löschen?`))) return;
    for (const log of group.logs) await deleteUploadedLog(log.log_id);
    await loadRecentLogs();
  }

  async function deleteAllLogs() {
    if (!recentLogs.length) return;
    if (!window.confirm(tr(`Delete all ${recentLogs.length} saved upload(s)?`, `Alle ${recentLogs.length} gespeicherten Uploads löschen?`))) return;
    for (const log of recentLogs) await deleteUploadedLog(log.log_id);
    await loadRecentLogs();
  }

  return (
    <section className="screen-grid">
      <section className="panel">
        <div className="table-heading">
          <PageIntro title={tr("Saved logs", "Gespeicherte Logs")} description={tr("Open an uploaded log without uploading it again.", "Öffnen Sie ein bereits hochgeladenes Log ohne erneuten Upload.")} />
          <div className="button-row">
            <button className="ghost" onClick={() => void loadRecentLogs()} type="button">{tr("Refresh", "Aktualisieren")}</button>
            <button
              className="ghost recent-log-delete"
              disabled={!recentLogs.length || recentLogsStatus === "loading"}
              onClick={() => void deleteAllLogs()}
              type="button"
            >
              {tr("Delete all", "Alle löschen")}
            </button>
          </div>
        </div>
      </section>
      {recentLogsStatus === "loading" && <section className="panel">{tr("Loading saved logs...", "Gespeicherte Logs werden geladen...")}</section>}
      {recentLogsError && <ErrorMessage message={recentLogsError} />}
      <section className="recent-log-list">
        {groupedLogs.map((group) => (
          <article
            className={group.logs.some((log) => log.log_id === activeLog?.log_id) ? "recent-log active" : "recent-log"}
            key={group.filename}
          >
            <div className="recent-log-heading">
              <strong>{group.filename}</strong>
              <span>{group.logs.length}</span>
            </div>
            <span>{fourWordContext(group.latest)}</span>
            <small>{formatShortDateTime(group.latest.created_at)}</small>
            <span className="muted">{group.latest.row_count ?? tr("Unknown", "Unbekannt")} {tr("rows", "Zeilen")} / {group.latest.columns.length} {tr("columns", "Spalten")}</span>
            <div className="button-row">
              <button onClick={() => void openUploadedLog(group.latest.log_id)} type="button">{tr("Open latest", "Neueste öffnen")}</button>
              <button className="ghost recent-log-delete" onClick={() => void deleteGroup(group)} type="button">{tr("Delete", "Löschen")}</button>
            </div>
            {group.logs.length > 1 && (
              <details className="saved-log-versions">
                <summary>{group.logs.length} {tr("saved versions", "gespeicherte Versionen")}</summary>
                {group.logs.map((log) => (
                  <button key={log.log_id} className="ghost" onClick={() => void openUploadedLog(log.log_id)} type="button">
                    v{log.version ?? 1} · {formatShortDateTime(log.created_at)}
                  </button>
                ))}
              </details>
            )}
          </article>
        ))}
        {!groupedLogs.length && recentLogsStatus !== "loading" && (
          <section className="panel"><p className="muted">{tr("No saved uploads yet.", "Noch keine gespeicherten Uploads.")}</p></section>
        )}
      </section>
    </section>
  );
}

type LogGroup = {
  filename: string;
  latest: LogUploadResponse;
  logs: LogUploadResponse[];
};

function groupLogsByFilename(logs: LogUploadResponse[]): LogGroup[] {
  const groups = new Map<string, LogUploadResponse[]>();
  for (const log of logs) {
    groups.set(log.original_filename, [...(groups.get(log.original_filename) ?? []), log]);
  }
  return [...groups.entries()]
    .map(([filename, items]) => {
      const sorted = [...items].sort((a, b) => b.created_at.localeCompare(a.created_at));
      return {
        filename,
        latest: sorted[0],
        logs: sorted,
      };
    })
    .sort((a, b) => b.latest.created_at.localeCompare(a.latest.created_at));
}
