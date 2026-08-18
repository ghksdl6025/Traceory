import { useEffect, useRef, useState, type DragEvent } from "react";
import { ArrowRight, FileSpreadsheet, RefreshCw } from "lucide-react";
import { confirmLogStructure, getMilestonePreview, saveColumnMapping, saveProcessContext } from "../api/logs";
import { tr } from "../locale";
import { readLastOpenedLogId } from "../navigation/recentAnalysis";
import { navigateInApp } from "../navigation/appNavigation";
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
  formatInteger,
  formatShortDateTime,
  inputTypeLabel,
  MappingSelect,
  PreviewTable,
  readUiError,
  roleForUploadColumn,
  SourceProfileSummary,
} from "./WorkbenchUi";

export function ImportScreen() {
  const [mode, setMode] = useState<"event_log" | "journey">("event_log");
  return (
    <section className="import-mode-shell">
      <div className="import-mode-picker">
        <button className="text-button" onClick={() => setMode(mode === "event_log" ? "journey" : "event_log")} type="button">
          {mode === "event_log"
            ? tr("Need to combine several files?", "Müssen Sie mehrere Dateien verbinden?")
            : tr("← Back to one file", "← Zurück zu einer Datei")}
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

function humanizeName(value: string): string {
  return value.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").replace(/\bid\b/gi, "").trim();
}

function workItemLabel(value: string): string {
  const label = humanizeName(value);
  return !label || /^(case|item|record)$/i.test(label) ? tr("Work item", "Arbeitsobjekt") : label;
}

function supportsWorkFile(file: File): boolean {
  return /\.(csv|xlsx)$/i.test(file.name);
}

const SAMPLE_LOG = `case_id,activity,timestamp,resource
1001,Receive order,2026-01-02 09:00:00,Ana
1001,Pack order,2026-01-03 09:00:00,Ben
1001,Ship order,2026-01-04 09:00:00,Cara
1002,Receive order,2026-01-03 09:00:00,Ana
1002,Pack order,2026-01-04 09:00:00,Ben
1002,Ship order,2026-01-05 09:00:00,Cara
1003,Receive order,2026-01-04 09:00:00,Ana
1003,Pack order,2026-01-05 09:00:00,Ben
1003,Ship order,2026-01-06 09:00:00,Cara
1004,Receive order,2026-01-05 09:00:00,Ana
1004,Pack order,2026-01-06 09:00:00,Ben
1004,Ship order,2026-01-07 09:00:00,Cara
1005,Receive order,2026-01-06 09:00:00,Ana
1005,Pack order,2026-01-07 09:00:00,Ben
1005,Ship order,2026-01-08 09:00:00,Cara
1006,Receive order,2026-01-07 09:00:00,Ana
1006,Pack order,2026-01-08 09:00:00,Ben
1006,Ship order,2026-01-09 09:00:00,Cara
1007,Receive order,2026-01-08 09:00:00,Ana
1007,Pack order,2026-01-09 09:00:00,Ben
1007,Ship order,2026-01-10 09:00:00,Cara
1008,Receive order,2026-01-09 09:00:00,Ana
1008,Pack order,2026-01-10 09:00:00,Ben
1008,Ship order,2026-01-11 09:00:00,Cara
1009,Receive order,2026-01-10 09:00:00,Ana
1009,Pack order,2026-01-20 09:00:00,Ben
1009,Ship order,2026-01-21 09:00:00,Cara
1010,Receive order,2026-01-11 09:00:00,Ana
1010,Pack order,2026-01-21 09:00:00,Ben
1010,Ship order,2026-01-22 09:00:00,Cara`;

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
  const [sampleError, setSampleError] = useState("");
  const [fileSelectionError, setFileSelectionError] = useState("");
  const [processName, setProcessName] = useState("");
  const [caseLabel, setCaseLabel] = useState("");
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
    setProcessName(activeLog.process_context?.process_name || humanizeName(activeLog.original_filename));
    setCaseLabel(activeLog.process_context?.case_label || workItemLabel(activeLog.column_mapping?.case_id_column ?? activeLog.detected_case_column ?? ""));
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

  async function trySampleLog() {
    if (uploading) return;
    setSampleError("");
    try {
      const log = await uploadEventLog(new File([SAMPLE_LOG], "Traceory sample orders.csv", { type: "text/csv" }));
      if (!log) return;
      await saveColumnMapping(log.log_id, {
        case_id_column: "case_id",
        activity_column: "activity",
        timestamp_column: "timestamp",
        resource_column: "resource",
      });
      navigateInApp(`/?log_id=${encodeURIComponent(log.log_id)}&screen=home`);
    } catch (error) {
      setSampleError(readUiError(error));
    }
  }

  function acceptDroppedFile(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    const dropped = event.dataTransfer.files[0];
    if (dropped) chooseFile(dropped);
  }

  function chooseFile(nextFile: File | null) {
    if (nextFile && !supportsWorkFile(nextFile)) {
      setFile(null);
      setFileSelectionError(tr("Choose a CSV or XLSX file.", "Wählen Sie eine CSV- oder XLSX-Datei."));
      return;
    }
    setFile(nextFile);
    setFileSelectionError("");
  }

  function setMappingColumn(key: keyof LogColumnMapping, value: string) {
    setMapping((current) => ({ ...current, [key]: value || null }));
    if (key === "case_id_column" && !activeLog?.process_context?.case_label) {
      setCaseLabel(workItemLabel(value));
    }
  }

  function mappingState(key: keyof LogColumnMapping): string {
    if (!mapping[key]) return tr("Missing", "Fehlt");
    if (activeLog?.column_mapping?.[key] === mapping[key]) return tr("Confirmed", "Bestätigt");
    return tr("Suggested — please confirm", "Vorgeschlagen — bitte bestätigen");
  }

  async function confirmWorkDefinition() {
    if (!activeLog || !canConfirmMapping || savingMapping) return;
    await saveProcessContext(activeLog.log_id, {
      summary: activeLog.process_context?.summary ?? "",
      process_name: processName.trim(),
      case_label: caseLabel.trim(),
      suggested_kpis: activeLog.process_context?.suggested_kpis ?? [],
      suggested_case_filters: activeLog.process_context?.suggested_case_filters ?? [],
    });
    await confirmColumnMapping(mapping);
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
        <p className="eyebrow">{tr("New analysis", "Neue Analyse")}</p>
        <h2>{tr("What work do you want to understand?", "Welche Arbeit möchten Sie verstehen?")}</h2>
        <p>{tr("Choose the spreadsheet you already use. Traceory will check the columns before starting the analysis.", "Wählen Sie die Tabelle, die Sie bereits verwenden. Traceory prüft die Spalten vor der Analyse.")}</p>
      </div>

      <div className="import-step-dots" aria-label={tr("Import steps", "Importschritte")}>
        {[
          tr("Choose file", "Datei wählen"),
          tr("Check file", "Datei prüfen"),
          tr("Match columns", "Spalten zuordnen"),
        ].map((label, index) => {
          const step = index + 1;
          return (
          <button
            aria-current={activeImportStep === step ? "step" : undefined}
            aria-label={tr(`Go to import step ${step}`, `Zu Importschritt ${step}`)}
            className={activeImportStep === step ? "active" : ""}
            key={step}
            onClick={() => scrollImportStep(step)}
            type="button"
          >
            <span>{step}</span>
            <strong>{label}</strong>
          </button>
        )})}
      </div>

      <div className="import-step-track" onScroll={syncImportStep} ref={stepTrackRef}>
        <section className="import-step import-start-step">
          <section className="panel upload-panel import-work-ticket">
            <div className="import-ticket-heading">
              <div>
                <p className="eyebrow">{tr("Your file", "Ihre Datei")}</p>
                <h3>{tr("Choose a CSV or Excel file", "CSV- oder Excel-Datei auswählen")}</h3>
              </div>
              <span>{tr("Recommended", "Empfohlen")}</span>
            </div>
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
                onChange={(event) => chooseFile(event.target.files?.[0] ?? null)}
                type="file"
              />
            </label>
            <button disabled={!file || uploading} onClick={submitUpload} type="button">
              {uploading ? tr("Checking file...", "Datei wird geprüft...") : tr("Use this file", "Diese Datei verwenden")}
            </button>
            {fileSelectionError && <ErrorMessage message={fileSelectionError} title={tr("This file type is not supported", "Dieser Dateityp wird nicht unterstützt")} />}
            {uploadError && <ErrorMessage message={uploadError} title={tr("Could not check this file", "Diese Datei konnte nicht geprüft werden")} />}
          </section>
          <aside className="sample-start-ticket">
            <p className="eyebrow">{tr("No file ready?", "Noch keine Datei bereit?")}</p>
            <h3>{tr("See an example first", "Zuerst ein Beispiel ansehen")}</h3>
            <p>{tr("Open a small order example and see the result without changing anything on your computer.", "Öffnen Sie ein kleines Bestellbeispiel. Auf Ihrem Computer wird nichts geändert.")}</p>
            <button className="sample-log-button ghost" data-tour="sample-data" disabled={uploading} onClick={() => void trySampleLog()} type="button">
              {uploading ? tr("Opening sample...", "Beispiel wird geöffnet...") : tr("Start with sample data", "Mit Beispieldaten starten")}
            </button>
            {sampleError && <ErrorMessage message={sampleError} />}
          </aside>
        </section>

        <section className="import-step">
          <section className="panel">
            <p className="eyebrow">{tr("File check", "Dateiprüfung")}</p>
            <h3>{tr("Check what Traceory found", "Prüfen, was Traceory erkannt hat")}</h3>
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
              <p className="muted">{tr("Choose a file first. Traceory will show its rows, columns, and any problems here.", "Wählen Sie zuerst eine Datei. Traceory zeigt hier Zeilen, Spalten und mögliche Probleme.")}</p>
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
        </section>

        <div className="import-step">
          {mappingError && <ErrorMessage message={mappingError} />}
          {activeLog ? (
            <>
              <section className="mapping-file-receipt" aria-label={tr("File check summary", "Zusammenfassung der Dateiprüfung")}>
                <FileSpreadsheet aria-hidden="true" />
                <div>
                  <strong>{activeLog.original_filename}</strong>
                  <span>{formatInteger(activeLog.row_count ?? 0)} {tr("rows", "Zeilen")} · {activeLog.columns.length} {tr("columns", "Spalten")} · {profile ? inputTypeLabel(profile.input_diagnosis.input_type) : tr("File checked", "Datei geprüft")}</span>
                </div>
                <button className="ghost" onClick={() => scrollImportStep(2)} type="button">{tr("Review file check", "Dateiprüfung ansehen")}</button>
              </section>
              {isMilestoneTable ? (
                <>
                  <section className="panel mapping-panel">
                    <div>
                      <p className="eyebrow">{tr("Match columns", "Spalten zuordnen")}</p>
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
                          ? tr("Opening process story...", "Prozess-Story wird geöffnet...")
                          : tr("Confirm and open process story", "Bestätigen und Prozess-Story öffnen")}
                      </button>
                    </>
                  )}
                </>
              ) : (
                <>
                  <section className="mapping-review" ref={mappingRef}>
                    <section className="panel mapping-panel">
                      <div>
                        <p className="eyebrow">{tr("Match columns", "Spalten zuordnen")}</p>
                        <h3>{tr("Confirm how your work is recorded", "Aufzeichnung der Arbeit bestätigen")}</h3>
                        <p className="muted">
                          {tr("Check Traceory's suggestions against the example values below.", "Prüfen Sie die Vorschläge von Traceory anhand der Beispielwerte unten.")}
                        </p>
                      </div>
                      <div className="mapping-grid">
                        <MappingSelect columns={previewColumns} label={tr("Which item is this?", "Welcher Vorgang ist das?")} required status={mappingState("case_id_column")} value={mapping.case_id_column} onChange={(value) => setMappingColumn("case_id_column", value)} />
                        <MappingSelect columns={previewColumns} label={tr("What happened?", "Was ist passiert?")} required status={mappingState("activity_column")} value={mapping.activity_column} onChange={(value) => setMappingColumn("activity_column", value)} />
                        <MappingSelect columns={previewColumns} label={tr("When did it happen?", "Wann ist es passiert?")} required status={mappingState("timestamp_column")} value={mapping.timestamp_column} onChange={(value) => setMappingColumn("timestamp_column", value)} />
                        <MappingSelect columns={previewColumns} label={tr("Who handled it? (optional)", "Wer hat es bearbeitet? (optional)")} status={mappingState("resource_column")} value={mapping.resource_column} onChange={(value) => setMappingColumn("resource_column", value)} />
                      </div>
                      <details>
                        <summary>{tr("Technical column roles", "Technische Spaltenrollen")}</summary>
                        <p className="muted">Case ID · Activity · Timestamp · Resource</p>
                      </details>
                      <div className="work-definition-grid">
                        <label className="mapping-field">
                          <span>{tr("Process name", "Prozessname")} *</span>
                          <input onChange={(event) => setProcessName(event.target.value)} value={processName} />
                        </label>
                        <label className="mapping-field">
                          <span>{tr("Name for one work item", "Name eines Arbeitsobjekts")} *</span>
                          <input onChange={(event) => setCaseLabel(event.target.value)} value={caseLabel} />
                        </label>
                        <div className="analysis-period">
                          <span>{tr("Analysis period", "Analysezeitraum")}</span>
                          <strong>{profile?.time_range.start ? formatShortDateTime(profile.time_range.start) : "—"} – {profile?.time_range.end ? formatShortDateTime(profile.time_range.end) : "—"}</strong>
                          <small>{tr("The full dated range in this file will be used.", "Der vollständige datierte Zeitraum dieser Datei wird verwendet.")}</small>
                        </div>
                      </div>
                    </section>
                    <div className="mapping-action-bar">
                      <span>{canConfirmMapping
                        ? tr("Required columns are ready.", "Die erforderlichen Spalten sind bereit.")
                        : tr("Choose the item, activity, and time columns.", "Wählen Sie Vorgang, Aktivität und Zeit aus.")}</span>
                      <button className="mapping-submit" disabled={!canConfirmMapping || !processName.trim() || !caseLabel.trim() || savingMapping} onClick={() => void confirmWorkDefinition()} type="button">
                        {savingMapping ? tr("Opening process story…", "Prozess-Story wird geöffnet…") : tr("Confirm and open process story", "Bestätigen und Prozess-Story öffnen")}
                      </button>
                    </div>
                    <details className="panel column-evidence-panel">
                      <summary className="column-evidence-heading">
                        <div>
                          <strong>{tr("Check the detected columns", "Erkannte Spalten prüfen")}</strong>
                          <small>{tr("Open only when you need sample values.", "Nur bei Bedarf Beispieldaten öffnen.")}</small>
                        </div>
                        <span>{activeLog.columns.length} {tr("columns", "Spalten")}</span>
                      </summary>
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
                    </details>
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
              <p className="eyebrow">{tr("Match columns", "Spalten zuordnen")}</p>
              <h3>{tr("Confirm how your work is recorded", "Aufzeichnung der Arbeit bestätigen")}</h3>
              <p className="muted">{tr("Add or open a saved work file first.", "Fügen Sie zuerst eine Arbeitsdatei hinzu oder öffnen Sie eine gespeicherte Arbeitsdatei.")}</p>
            </section>
          )}
          {preview && (
            <details className="preview-disclosure">
              <summary>{tr("See example rows", "Beispielzeilen anzeigen")}</summary>
              <PreviewTable columns={preview.columns} rows={preview.rows} />
            </details>
          )}
        </div>
      </div>
    </section>
  );
}

export function LogsScreen() {
  const [deleteStatus, setDeleteStatus] = useState<"idle" | "deleting">("idle");
  const [deleteError, setDeleteError] = useState("");
  const {
    activeLog,
    recentLogs,
    recentLogsStatus,
    recentLogsError,
    loadRecentLogs,
    deleteUploadedLog,
  } = useWorkbench();
  const groupedLogs = groupLogsByFilename(recentLogs);
  const lastOpenedLogId = activeLog?.log_id ?? readLastOpenedLogId();
  const featuredGroup = groupedLogs.find((group) => group.logs.some((log) => log.log_id === lastOpenedLogId)) ?? groupedLogs[0];
  const featuredLog = featuredGroup?.logs.find((log) => log.log_id === lastOpenedLogId) ?? featuredGroup?.latest;
  const earlierGroups = groupedLogs.filter((group) => group !== featuredGroup);

  function openStory(logId: string) {
    navigateInApp(`/?log_id=${encodeURIComponent(logId)}&screen=home`);
  }

  async function deleteGroup(group: LogGroup) {
    if (deleteStatus === "deleting") return;
    if (!window.confirm(tr(`Delete ${group.logs.length} saved upload(s) for ${group.filename}?`, `${group.logs.length} gespeicherte Upload(s) für ${group.filename} löschen?`))) return;
    await deleteLogs(group.logs);
  }

  async function deleteAllLogs() {
    if (!recentLogs.length || deleteStatus === "deleting") return;
    if (!window.confirm(tr(`Delete all ${recentLogs.length} saved upload(s)?`, `Alle ${recentLogs.length} gespeicherten Uploads löschen?`))) return;
    await deleteLogs(recentLogs);
  }

  async function deleteLogs(logs: LogUploadResponse[]) {
    setDeleteStatus("deleting");
    setDeleteError("");
    try {
      for (const log of logs) await deleteUploadedLog(log.log_id);
    } catch {
      setDeleteError(tr("Some files could not be deleted. Refresh the list and try again.", "Einige Dateien konnten nicht gelöscht werden. Aktualisieren Sie die Liste und versuchen Sie es erneut."));
    } finally {
      await loadRecentLogs();
      setDeleteStatus("idle");
    }
  }

  return (
    <section className="analysis-history">
      {recentLogsStatus === "loading" && <section className="panel analysis-history-loading" aria-live="polite">{tr("Loading recent analyses...", "Letzte Analysen werden geladen...")}</section>}
      {recentLogsError && <ErrorMessage message={recentLogsError} onRetry={loadRecentLogs} />}
      {deleteError && <ErrorMessage message={deleteError} onRetry={() => { setDeleteError(""); return loadRecentLogs(); }} />}
      {deleteStatus === "deleting" && <p className="analysis-history-action-status" aria-live="polite">{tr("Updating saved analyses...", "Gespeicherte Analysen werden aktualisiert...")}</p>}

      {featuredGroup && featuredLog && (
        <section className="analysis-history-current" aria-labelledby="continue-analysis-heading">
          <div className="analysis-history-section-heading">
            <div>
              <h2 id="continue-analysis-heading">{tr("Continue where you left off", "Dort weitermachen, wo Sie aufgehört haben")}</h2>
              <p>{tr("Open the last analysis you worked on.", "Öffnen Sie die zuletzt bearbeitete Analyse.")}</p>
            </div>
            <button className="ghost analysis-history-refresh" disabled={recentLogsStatus === "loading"} onClick={() => void loadRecentLogs()} type="button">
              <RefreshCw aria-hidden="true" size={17} />
              {tr("Refresh", "Aktualisieren")}
            </button>
          </div>
          <article className="analysis-history-featured">
            <div className="analysis-history-file-icon"><FileSpreadsheet aria-hidden="true" size={24} /></div>
            <div className="analysis-history-featured-copy">
              <div className="analysis-history-title-row">
                <h3>{featuredGroup.filename}</h3>
                <span className="analysis-history-status current">{tr("Last opened", "Zuletzt geöffnet")}</span>
              </div>
              <p>{analysisContext(featuredLog)}</p>
              <div className="analysis-history-meta">
                <span>{formatShortDateTime(featuredLog.created_at)}</span>
                <span>{formatInteger(featuredLog.row_count ?? 0)} {tr("rows", "Zeilen")}</span>
                <span>{featuredLog.columns.length} {tr("columns", "Spalten")}</span>
                <span className={`analysis-history-readiness ${featuredLog.column_mapping ? "ready" : "attention"}`}>{analysisReadiness(featuredLog)}</span>
              </div>
            </div>
            <div className="analysis-history-featured-actions">
              <button className="primary-button analysis-history-open" onClick={() => openStory(featuredLog.log_id)} type="button">
                {tr("Continue analysis", "Analyse fortsetzen")}
                <ArrowRight aria-hidden="true" size={18} />
              </button>
              <button className="ghost recent-log-delete" disabled={deleteStatus === "deleting"} onClick={() => void deleteGroup(featuredGroup)} type="button">{tr("Delete", "Löschen")}</button>
            </div>
          </article>
        </section>
      )}

      {earlierGroups.length > 0 && (
        <section className="analysis-history-earlier" aria-labelledby="earlier-analyses-heading">
          <div className="analysis-history-section-heading">
            <div>
              <h2 id="earlier-analyses-heading">{tr("Earlier analyses", "Frühere Analysen")}</h2>
              <p>{tr(`${earlierGroups.length} more work file${earlierGroups.length === 1 ? "" : "s"}`, `${earlierGroups.length} weitere Arbeitsdatei${earlierGroups.length === 1 ? "" : "en"}`)}</p>
            </div>
            <button className="ghost recent-log-delete" disabled={deleteStatus === "deleting"} onClick={() => void deleteAllLogs()} type="button">{tr("Delete all", "Alle löschen")}</button>
          </div>
          <div className="analysis-history-list">
            {earlierGroups.map((group) => (
              <article className="analysis-history-row" key={group.filename}>
                <div className="analysis-history-file-icon"><FileSpreadsheet aria-hidden="true" size={21} /></div>
                <div className="analysis-history-row-copy">
                  <div className="analysis-history-title-row">
                    <h3>{group.filename}</h3>
                    <span className={`analysis-history-status ${group.latest.column_mapping ? "ready" : "attention"}`}>{analysisReadiness(group.latest)}</span>
                  </div>
                  <p>{analysisContext(group.latest)}</p>
                  <div className="analysis-history-meta">
                    <span>{formatShortDateTime(group.latest.created_at)}</span>
                    <span>{formatInteger(group.latest.row_count ?? 0)} {tr("rows", "Zeilen")}</span>
                    <span>{group.latest.columns.length} {tr("columns", "Spalten")}</span>
                  </div>
                  {group.logs.length > 1 && (
                    <details className="saved-log-versions">
                      <summary>{group.logs.length} {tr("versions", "Versionen")}</summary>
                      <div>
                        {group.logs.map((log) => (
                          <button key={log.log_id} className="ghost" onClick={() => openStory(log.log_id)} type="button">
                            v{log.version ?? 1} · {formatShortDateTime(log.created_at)}
                          </button>
                        ))}
                      </div>
                    </details>
                  )}
                </div>
                <div className="analysis-history-row-actions">
                  <button onClick={() => openStory(group.latest.log_id)} type="button">{tr("Open", "Öffnen")}</button>
                  <button className="ghost recent-log-delete" disabled={deleteStatus === "deleting"} onClick={() => void deleteGroup(group)} type="button">{tr("Delete", "Löschen")}</button>
                </div>
              </article>
            ))}
          </div>
        </section>
      )}

      {!groupedLogs.length && recentLogsStatus !== "loading" && !recentLogsError && (
        <section className="analysis-history-empty">
          <div className="analysis-history-file-icon"><FileSpreadsheet aria-hidden="true" size={26} /></div>
          <h2>{tr("No analyses yet", "Noch keine Analysen")}</h2>
          <p>{tr("Add a work file or try the sample to see your first analysis here.", "Fügen Sie eine Arbeitsdatei hinzu oder testen Sie das Beispiel.")}</p>
          <a className="button-link primary-button" href="/?screen=import">{tr("Start new analysis", "Neue Analyse starten")}</a>
        </section>
      )}
    </section>
  );
}

function analysisContext(log: LogUploadResponse): string {
  const summary = log.process_context?.summary?.replace(/^agent estimate:\s*/i, "").trim();
  if (!summary || /not been inferred|nicht erkannt/i.test(summary)) return tr("Work file analysis", "Analyse der Arbeitsdatei");
  return summary.split(/\s+/).slice(0, 7).join(" ");
}

function analysisReadiness(log: LogUploadResponse): string {
  return log.column_mapping
    ? tr("Ready to review", "Bereit zur Prüfung")
    : tr("Finish column setup", "Spaltenzuordnung abschließen");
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
