import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FilePlus2,
  FileText,
  RotateCcw,
  Save,
  Sparkles,
} from "lucide-react";
import { useEffect, useState, type DragEvent } from "react";
import {
  applyJourneyRecipe,
  buildJourney,
  confirmJourneyRelationship,
  confirmJourneySteps,
  createJourney,
  getJourneyRecipeOptions,
  getJourneyStepSuggestions,
  getProcessAssistance,
  getProcessDraft,
  getRelationshipSuggestions,
  markJourneyInvestigationReviewed,
  previewJourneySteps,
  saveJourneyRecipe,
  setJourneySourcePurpose,
  validateJourneyAttributeMapping,
  undoJourney,
} from "../api/journeys";
import { confirmLogStructure, uploadLog } from "../api/logs";
import { tr } from "../locale";
import { navigateInApp } from "../navigation/appNavigation";
import type {
  JourneyRecipeCompatibility,
  JourneyRecord,
  JourneyStep,
  JourneyStepPreviewResponse,
  ProcessAssistanceResponse,
  ProcessDraftResponse,
  LogUploadResponse,
  RelationshipSuggestionsResponse,
} from "../types/api";
import { JourneyKnowledgeGraph } from "./JourneyKnowledgeGraph";
import { useWorkbench } from "./WorkbenchProvider";

import {
  ErrorMessage,
  formatShortDateTime,
  LoadingPanel,
  Metric,
  readUiError,
} from "./WorkbenchUi";

export function ProcessFirstJourneyBuilder() {
  const [files, setFiles] = useState<File[]>([]);
  const [uploadedLogs, setUploadedLogs] = useState<LogUploadResponse[]>([]);
  const [structureLabels, setStructureLabels] = useState<string[]>([]);
  const [structureHeaderMode, setStructureHeaderMode] = useState<"first_row_is_names" | "all_rows_are_data">("all_rows_are_data");
  const [draft, setDraft] = useState<ProcessDraftResponse | null>(null);
  const [assistance, setAssistance] = useState<ProcessAssistanceResponse | null>(null);
  const [desiredProcess, setDesiredProcess] = useState("");
  const [assistanceLoading, setAssistanceLoading] = useState(false);
  const [selectedCandidateId, setSelectedCandidateId] = useState<string | null>(null);
  const [status, setStatus] = useState<"idle" | "loading" | "ready" | "building">("idle");
  const [error, setError] = useState("");
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [attributeSelections, setAttributeSelections] = useState<Record<string, { identifier: string; columns: string[] }>>({});
  const activeCandidate = draft?.candidates.find(
    (candidate) => candidate.candidate_id === selectedCandidateId,
  ) ?? draft?.candidates[0] ?? null;
  const assistedCandidates = new Map(
    assistance?.candidates.map((candidate) => [candidate.candidate_id, candidate]) ?? [],
  );
  const activeAssistance = activeCandidate
    ? assistedCandidates.get(activeCandidate.candidate_id)
    : null;

  function selectFiles(selected: FileList | null) {
    setFiles(Array.from(selected ?? []).slice(0, 10));
    setDraft(null);
    setUploadedLogs([]);
    setStructureLabels([]);
    setStructureHeaderMode("all_rows_are_data");
    setAssistance(null);
    setDesiredProcess("");
    setSelectedCandidateId(null);
    setError("");
  }

  async function startJourney(uploaded: LogUploadResponse[]) {
    setStatus("loading");
    setError("");
    try {
      const journey = await createJourney(uploaded.map((log) => log.log_id));
      const found = await getProcessDraft(journey.journey_id);
      setDraft(found);
      setSelectedCandidateId(found.selected_candidate_id);
      setStatus("ready");
      void getProcessAssistance(found.journey_id)
        .then(async (result) => {
          setAssistance(result);
          if (result.validated_relationships?.length) {
            const enriched = await getProcessDraft(found.journey_id);
            setDraft(enriched);
            setSelectedCandidateId(enriched.selected_candidate_id);
          }
        })
        .catch(() => undefined);
    } catch (nextError) {
      setError(readUiError(nextError));
      setStatus("idle");
    }
  }

  async function findProcess() {
    if (files.length < 2) return;
    setStatus("loading");
    setError("");
    try {
      const uploaded = await Promise.all(files.map(uploadLog));
      const pending = uploaded.find((log) => !log.confirmed_header_mode && !log.header_detected);
      if (pending) {
        setUploadedLogs(uploaded);
        setStructureLabels(pending.columns);
        setStatus("ready");
        return;
      }
      await startJourney(uploaded);
    } catch (nextError) {
      setError(readUiError(nextError));
      setStatus("idle");
    }
  }

  const pendingStructure = uploadedLogs.find((log) => !log.confirmed_header_mode && !log.header_detected) ?? null;

  async function confirmJourneyStructure() {
    if (!pendingStructure) return;
    setStatus("loading");
    setError("");
    try {
      const confirmed = await confirmLogStructure(pendingStructure.log_id, {
        header_mode: structureHeaderMode,
        columns: structureLabels,
      });
      const updated = uploadedLogs.map((log) => log.log_id === confirmed.log_id ? confirmed : log);
      const next = updated.find((log) => !log.confirmed_header_mode && !log.header_detected);
      setUploadedLogs(updated);
      if (next) {
        setStructureLabels(next.columns);
        setStructureHeaderMode("all_rows_are_data");
        setStatus("ready");
      } else {
        await startJourney(updated);
      }
    } catch (nextError) {
      setError(readUiError(nextError));
      setStatus("ready");
    }
  }

  async function askForDesiredProcess() {
    const requested = desiredProcess.trim();
    if (!draft || !requested) return;
    setAssistanceLoading(true);
    setError("");
    try {
      const result = await getProcessAssistance(draft.journey_id, requested);
      setAssistance(result);
      if (result.validated_relationships?.length) {
        setDraft(await getProcessDraft(draft.journey_id));
      }
      if (result.desired_process?.matched_candidate_id) {
        setSelectedCandidateId(result.desired_process.matched_candidate_id);
      }
    } catch (nextError) {
      setError(readUiError(nextError));
    } finally {
      setAssistanceLoading(false);
    }
  }

  async function exploreProcess() {
    if (!draft || !activeCandidate || activeCandidate.status !== "ready") return;
    setStatus("building");
    setError("");
    try {
      sessionStorage.setItem(`traceory:pending-build:${draft.journey_id}`, JSON.stringify({
        sourceLogIds: activeCandidate.source_log_ids,
        suggestionIds: activeCandidate.relationships.map((item) => item.suggestion_id),
        steps: activeCandidate.stages,
      }));
      const params = new URLSearchParams({
        journey: draft.journey_id,
        screen: "process",
      });
      navigateInApp(`${window.location.pathname}?${params.toString()}`);
    } catch (nextError) {
      setError(readUiError(nextError));
      setStatus("ready");
    }
  }

  async function chooseSourcePurpose(logId: string, purpose: "process_steps" | "descriptive_attributes" | "excluded") {
    if (!draft || !activeCandidate) return;
    setError("");
    try {
      await setJourneySourcePurpose(draft.journey_id, logId, purpose);
      const refreshed = await getProcessDraft(draft.journey_id);
      setDraft(refreshed);
      setSelectedCandidateId(refreshed.selected_candidate_id);
    } catch (nextError) {
      setError(readUiError(nextError));
    }
  }

  async function saveAttributes(logId: string) {
    if (!draft || !activeCandidate) return;
    const selection = attributeSelections[logId];
    if (!selection?.identifier || !selection.columns.length) return;
    setError("");
    try {
      await validateJourneyAttributeMapping(draft.journey_id, {
        source_log_id: logId,
        source_identifier_column: selection.identifier,
        attribute_columns: selection.columns,
        source_log_ids: activeCandidate.source_log_ids,
        relationship_suggestion_ids: activeCandidate.relationships.map((item) => item.suggestion_id),
      });
      setDraft(await getProcessDraft(draft.journey_id));
    } catch (nextError) {
      setError(readUiError(nextError));
    }
  }

  return (
    <section className="journey-start process-first-start">
      <div className="hero-copy">
        <h2>{tr("Find the work hidden in your files", "Finden Sie die Arbeit in Ihren Dateien")}</h2>
        <p>{tr(
          "Add the files your team uses. Traceory will look for the process they describe.",
          "Fügen Sie die Dateien hinzu, die Ihr Team verwendet. Traceory sucht nach dem Prozess darin.",
        )}</p>
      </div>
      {!draft ? (
        <>
        <section className="panel upload-panel">
          <p className="eyebrow">{tr("Step 1", "Schritt 1")}</p>
          <h3>{tr("Add business files", "Geschäftsdateien hinzufügen")}</h3>
          <label
            className="drop-target"
            onDragOver={(event) => event.preventDefault()}
            onDrop={(event) => {
              event.preventDefault();
              selectFiles(event.dataTransfer.files);
            }}
          >
            <strong>{files.length ? tr(`${files.length} files ready`, `${files.length} Dateien bereit`) : tr("Drop CSV or XLSX files here", "CSV- oder XLSX-Dateien hier ablegen")}</strong>
            <span>{tr("or click to browse your computer", "oder klicken, um Ihren Computer zu durchsuchen")}</span>
            <input
              accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              multiple
              onChange={(event) => selectFiles(event.target.files)}
              type="file"
            />
          </label>
          {files.length > 0 && <p className="muted">{files.map((file) => file.name).join(" · ")}</p>}
          <button disabled={files.length < 2 || status === "loading"} onClick={() => void findProcess()} type="button">
            {status === "loading" ? tr("Finding your process...", "Prozess wird gesucht...") : tr("Find my process", "Meinen Prozess finden")}
          </button>
        </section>
        {pendingStructure && (
          <section className="panel mapping-panel">
            <p className="eyebrow">{tr("Confirm this file", "Diese Datei bestätigen")}</p>
            <h3>{tr(`${pendingStructure.original_filename} has no trustworthy column names`, `${pendingStructure.original_filename} hat keine verlässlichen Spaltennamen`)}</h3>
            <p className="muted">{tr("Confirm whether the first row contains names before Traceory looks for a process.", "Bestätigen Sie, ob die erste Zeile Namen enthält, bevor Traceory nach einem Prozess sucht.")}</p>
            <label><input checked={structureHeaderMode === "first_row_is_names"} name="journey-header-mode" onChange={() => setStructureHeaderMode("first_row_is_names")} type="radio" /> {tr("First row contains names", "Erste Zeile enthält Namen")}</label>
            <label><input checked={structureHeaderMode === "all_rows_are_data"} name="journey-header-mode" onChange={() => setStructureHeaderMode("all_rows_are_data")} type="radio" /> {tr("Every row is data", "Jede Zeile enthält Daten")}</label>
            {structureHeaderMode === "all_rows_are_data" && structureLabels.map((label, index) => (
              <label className="mapping-field" key={index}>
                <span>{tr(`Column ${index + 1} name`, `Name für Spalte ${index + 1}`)}</span>
                <input onChange={(event) => setStructureLabels((items) => items.map((item, itemIndex) => itemIndex === index ? event.target.value : item))} value={label} />
              </label>
            ))}
            <button disabled={status === "loading" || (structureHeaderMode === "all_rows_are_data" && structureLabels.some((label) => !label.trim()))} onClick={() => void confirmJourneyStructure()} type="button">
              {status === "loading" ? tr("Saving and checking...", "Wird gespeichert und geprüft...") : tr("Confirm structure", "Struktur bestätigen")}
            </button>
          </section>
        )}
        {error && <ErrorMessage message={error} />}
        </>
      ) : (
        <section className="process-atlas-shell">
          <header className="process-atlas-heading">
            <div>
              <p className="eyebrow">{tr("Possible processes", "Mögliche Prozesse")}</p>
              <h2>{tr("Choose the work you want to explore", "Wählen Sie den Ablauf, den Sie untersuchen möchten")}</h2>
              <p>{tr(
                "Traceory grouped files only where identifiers and dated history support a process.",
                "Traceory gruppiert Dateien nur, wenn Kennungen und datierte Verläufe einen Prozess belegen.",
              )}</p>
            </div>
            <button className="ghost" onClick={() => selectFiles(null)} type="button">
              {tr("Change files", "Dateien ändern")}
            </button>
          </header>

          <form
            className="process-atlas-request"
            onSubmit={(event) => {
              event.preventDefault();
              void askForDesiredProcess();
            }}
          >
            <label htmlFor="desired-process">
              {tr("Looking for a specific process?", "Suchen Sie einen bestimmten Prozess?")}
            </label>
            <div>
              <input
                id="desired-process"
                onChange={(event) => setDesiredProcess(event.target.value)}
                placeholder={tr(
                  "For example: order to payment",
                  "Zum Beispiel: Bestellung bis Zahlung",
                )}
                value={desiredProcess}
              />
              <button disabled={!desiredProcess.trim() || assistanceLoading} type="submit">
                <Sparkles aria-hidden="true" size={17} />
                {assistanceLoading
                  ? tr("Checking...", "Wird geprüft...")
                  : tr("Check my files", "Meine Dateien prüfen")}
              </button>
            </div>
            {assistance?.desired_process && (
              <section className="process-atlas-request-result" aria-live="polite">
                <strong>{assistance.desired_process.summary}</strong>
                {[
                  ...assistance.desired_process.required_fields,
                  ...assistance.desired_process.required_relationships,
                ].map((item) => <span key={item}>{item}</span>)}
              </section>
            )}
          </form>

          <div className="process-atlas">
            <nav className="process-atlas-master" aria-label={tr("Possible processes", "Mögliche Prozesse")}>
              <div className="process-atlas-section-heading">
                <h3>{tr("Processes found", "Gefundene Prozesse")}</h3>
                <span>{draft.candidates.length}</span>
              </div>
              <div className="process-atlas-list">
                {draft.candidates.map((candidate) => (
                  <button
                    aria-current={candidate.candidate_id === activeCandidate?.candidate_id ? "true" : undefined}
                    className={candidate.candidate_id === activeCandidate?.candidate_id ? "active" : ""}
                    key={candidate.candidate_id}
                    onClick={() => {
                      setSelectedCandidateId(candidate.candidate_id);
                      setError("");
                    }}
                    type="button"
                  >
                    <span className={`process-candidate-state ${candidate.status}`} aria-hidden="true" />
                    <span className="process-candidate-copy">
                      <strong>{assistedCandidates.get(candidate.candidate_id)?.title ?? candidate.title}</strong>
                      <small>{tr(
                        `${candidate.source_filenames.length} supporting file${candidate.source_filenames.length === 1 ? "" : "s"}`,
                        `${candidate.source_filenames.length} unterstützende Datei${candidate.source_filenames.length === 1 ? "" : "en"}`,
                      )}</small>
                    </span>
                    <span className="process-candidate-score">{candidate.completeness_score}%</span>
                  </button>
                ))}
              </div>
            </nav>

            <main className="process-atlas-canvas">
              <div className="process-atlas-process-heading">
                <div>
                  <p className="eyebrow">{tr("Selected process", "Ausgewählter Prozess")}</p>
                  <h2>{activeAssistance?.title ?? activeCandidate?.title ?? draft.title}</h2>
                  <p>{activeAssistance?.summary ?? activeCandidate?.summary ?? draft.summary}</p>
                </div>
                <span className={`process-readiness ${activeCandidate?.status ?? "needs_data"}`}>
                  {activeCandidate?.status === "ready"
                    ? tr("Ready to explore", "Bereit zur Analyse")
                    : tr("More data needed", "Weitere Daten erforderlich")}
                </span>
              </div>

              {activeCandidate && (
                <JourneyKnowledgeGraph
                  candidateId={activeCandidate.candidate_id}
                  journeyId={draft.journey_id}
                  refreshToken={assistance?.validated_relationships?.length ?? 0}
                />
              )}

              {activeCandidate?.status === "ready" ? (
                <section className="process-atlas-flow" aria-label={tr("Dated process steps", "Datierte Prozessschritte")}>
                  <h3>{tr("How the work moves", "So verläuft die Arbeit")}</h3>
                  <ol>
                    {activeCandidate.stages.map((stage, index) => (
                      <li key={stage.step_id}>
                        <span>{index + 1}</span>
                        <div>
                          <strong>{stage.activity_name}</strong>
                          <small>{stage.source_filename}</small>
                        </div>
                      </li>
                    ))}
                  </ol>
                </section>
              ) : (
                <section className="process-atlas-empty">
                  <FilePlus2 aria-hidden="true" size={24} />
                  <div>
                    <h3>{tr("This process needs one more piece of evidence", "Für diesen Prozess fehlt noch ein Nachweis")}</h3>
                    <p>{activeCandidate?.gaps[0]?.message}</p>
                  </div>
                </section>
              )}

              <div className="process-atlas-primary-action">
                <button
                  disabled={activeCandidate?.status !== "ready" || status === "building"}
                  onClick={() => void exploreProcess()}
                  type="button"
                >
                  {status === "building"
                    ? tr("Opening process...", "Prozess wird geöffnet...")
                    : tr("Explore this process", "Diesen Prozess untersuchen")}
                </button>
                <span>{tr(
                  "Opens the Process Story with source evidence.",
                  "Öffnet die Process Story mit Quelldaten.",
                )}</span>
              </div>

              <details className="process-atlas-connections">
                <summary>{tr("How Traceory connected this", "So hat Traceory die Dateien verbunden")}</summary>
                {activeCandidate?.relationships.length ? (
                  <div className="process-atlas-relationship-list">
                    {activeCandidate.relationships.map((relationship) => (
                      <div key={relationship.suggestion_id}>
                        <span>
                          <strong>{relationship.left_filename}</strong>
                          <small>{relationship.left_column}</small>
                        </span>
                        <b aria-label={tr("connects to", "verbunden mit")}>→</b>
                        <span>
                          <strong>{relationship.right_filename}</strong>
                          <small>{relationship.right_column}</small>
                        </span>
                        <output>{Math.round(Math.min(relationship.left_match_rate, relationship.right_match_rate) * 100)}%</output>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="muted">{tr("No safe file connection is available yet.", "Noch ist keine sichere Dateiverbindung verfügbar.")}</p>
                )}
              </details>
            </main>

            <aside className="process-atlas-evidence">
              <section>
                <h3>{tr("Supporting files", "Unterstützende Dateien")}</h3>
                <ul className="process-atlas-files">
                  {draft.files?.map((file) => (
                    <li key={file.log_id}>
                      <FileText aria-hidden="true" size={17} /><span>{file.filename}</span>
                      <select
                        aria-label={`Use ${file.filename} as`}
                        onChange={(event) => void chooseSourcePurpose(file.log_id, event.target.value as "process_steps" | "descriptive_attributes" | "excluded")}
                        value={draft.source_purposes?.[file.log_id] ?? "process_steps"}
                      >
                        <option value="process_steps">{tr("Process steps", "Prozessschritte")}</option>
                        <option value="descriptive_attributes">{tr("Descriptive information", "Beschreibende Informationen")}</option>
                        <option value="excluded">{tr("Do not use", "Nicht verwenden")}</option>
                      </select>
                      {draft.source_purposes?.[file.log_id] === "descriptive_attributes" && (
                        <div className="mapping-field">
                          <label>
                            <span>{tr("Shared identifier", "Gemeinsame Kennung")}</span>
                            <select
                              onChange={(event) => setAttributeSelections((current) => ({ ...current, [file.log_id]: { identifier: event.target.value, columns: current[file.log_id]?.columns ?? [] } }))}
                              value={attributeSelections[file.log_id]?.identifier ?? ""}
                            >
                              <option value="">{tr("Choose column", "Spalte auswählen")}</option>
                              {file.columns.map((column) => <option key={column} value={column}>{column}</option>)}
                            </select>
                          </label>
                          {file.columns.filter((column) => column !== attributeSelections[file.log_id]?.identifier).map((column) => (
                            <label key={column}>
                              <input
                                checked={attributeSelections[file.log_id]?.columns.includes(column) ?? false}
                                onChange={(event) => setAttributeSelections((current) => {
                                  const previous = current[file.log_id] ?? { identifier: "", columns: [] };
                                  return { ...current, [file.log_id]: { ...previous, columns: event.target.checked ? [...previous.columns, column] : previous.columns.filter((item) => item !== column) } };
                                })}
                                type="checkbox"
                              /> {column}
                            </label>
                          ))}
                          <button disabled={!attributeSelections[file.log_id]?.identifier || !attributeSelections[file.log_id]?.columns.length} onClick={() => void saveAttributes(file.log_id)} type="button">
                            {tr("Check and add attributes", "Attribute prüfen und hinzufügen")}
                          </button>
                        </div>
                      )}
                    </li>
                  ))}
                </ul>
              </section>
              <section>
                <h3>{tr("Data check", "Datenprüfung")}</h3>
                {activeCandidate?.gaps.length ? (
                  <ul className="process-atlas-gaps">
                    {activeCandidate.gaps.map((gap) => (
                      <li key={gap.code}><FilePlus2 aria-hidden="true" size={17} /><span>{gap.message}</span></li>
                    ))}
                  </ul>
                ) : (
                  <p className="process-atlas-complete">
                    <CheckCircle2 aria-hidden="true" size={18} />
                    <span>{tr("Identifiers, dates, and matched history are available.", "Kennungen, Datumsangaben und passende Verläufe sind vorhanden.")}</span>
                  </p>
                )}
              </section>
              {activeCandidate?.status === "ready"
                && activeCandidate.candidate_id === draft.selected_candidate_id
                && draft.warnings.length > 0 && (
                  <section>
                    <h3>{tr("Checks to review", "Zu prüfende Hinweise")}</h3>
                    {draft.warnings.map((warning) => <p className="muted" key={warning}>{warning}</p>)}
                  </section>
                )}
            </aside>
          </div>

          {error && <ErrorMessage message={error} />}
          <div className="process-atlas-advanced-action">
            <button className="ghost" onClick={() => setShowAdvanced((value) => !value)} type="button">
              {showAdvanced
                ? tr("Hide Advanced", "Erweitert ausblenden")
                : tr("Advanced: review all file connections", "Erweitert: alle Dateiverbindungen prüfen")}
            </button>
          </div>
          {showAdvanced && (
            <details className="advanced-matching" open>
              <summary>{tr("Advanced file matching", "Erweiterter Dateiabgleich")}</summary>
              <p className="muted">{tr(
                "Use this only when the suggested processes or file connections need correction.",
                "Nutzen Sie dies nur, wenn die vorgeschlagenen Prozesse oder Dateiverbindungen korrigiert werden müssen.",
              )}</p>
              <JourneyBuilderStart />
            </details>
          )}
        </section>
      )}
      {error && !draft && <ErrorMessage message={error} />}
    </section>
  );
}

function JourneyBuilderStart() {
  const { openUploadedLog } = useWorkbench();
  const [files, setFiles] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);
  const [journey, setJourney] = useState<JourneyRecord | null>(null);
  const [suggestions, setSuggestions] = useState<RelationshipSuggestionsResponse | null>(null);
  const [recipeOptions, setRecipeOptions] = useState<JourneyRecipeCompatibility[]>([]);
  const [selectedRelationshipIds, setSelectedRelationshipIds] = useState<Set<string>>(new Set());
  const [anchorLogId, setAnchorLogId] = useState<string | null>(null);
  const [activeRelationshipId, setActiveRelationshipId] = useState<string | null>(null);
  const [status, setStatus] = useState<"idle" | "loading" | "ready" | "confirmed">("idle");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const compatibleRecipes = recipeOptions.filter((option) => option.compatible);
  const incompatibleRecipes = recipeOptions.filter((option) => !option.compatible);
  const visibleRelationships = suggestions?.suggestions ?? [];
  const activeRelationship = suggestions?.suggestions.find(
    (item) => item.suggestion_id === activeRelationshipId,
  ) ?? visibleRelationships[0] ?? null;

  function selectFiles(selected: FileList | null) {
    const nextFiles = Array.from(selected ?? []);
    setFiles(nextFiles.slice(0, 10));
    setJourney(null);
    setSuggestions(null);
    setRecipeOptions([]);
    setSelectedRelationshipIds(new Set());
    setAnchorLogId(null);
    setActiveRelationshipId(null);
    setStatus("idle");
    setNotice("");
    setError(nextFiles.length > 10
      ? tr("Add up to ten files at a time. The first ten were selected.", "Fügen Sie bis zu zehn Dateien gleichzeitig hinzu. Die ersten zehn wurden ausgewählt.")
      : "");
  }

  function dropFiles(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setDragging(false);
    selectFiles(event.dataTransfer.files);
  }

  async function inspectRelationship() {
    if (files.length < 2) return;
    setStatus("loading");
    setError("");
    try {
      const uploaded = await Promise.all(files.map(uploadLog));
      const created = await createJourney(uploaded.map((log) => log.log_id));
      setJourney(created);
      const options = await getJourneyRecipeOptions(created.journey_id);
      setRecipeOptions(options);
      if (!options.some((option) => option.compatible)) {
        await loadRelationships(created.journey_id);
      }
      setStatus("ready");
    } catch (nextError) {
      setStatus("idle");
      setError(readUiError(nextError));
    }
  }

  async function loadRelationships(journeyId: string) {
    const found = await getRelationshipSuggestions(journeyId);
    setSuggestions(found);
    setSelectedRelationshipIds(new Set(found.recommended_suggestion_ids));
    setAnchorLogId(found.recommended_anchor_log_id ?? null);
    setActiveRelationshipId(
      found.recommended_suggestion_ids[0] ?? found.suggestions[0]?.suggestion_id ?? null,
    );
  }

  function toggleRelationship(suggestionId: string) {
    setSelectedRelationshipIds((current) => {
      const next = new Set(current);
      if (next.has(suggestionId)) next.delete(suggestionId);
      else {
        const chosen = suggestions?.suggestions.find(
          (item) => item.suggestion_id === suggestionId,
        );
        if (chosen) {
          suggestions?.suggestions.forEach((item) => {
            const samePair = new Set([
              chosen.left_log_id,
              chosen.right_log_id,
              item.left_log_id,
              item.right_log_id,
            ]).size === 2;
            if (samePair) next.delete(item.suggestion_id);
          });
        }
        next.add(suggestionId);
      }
      return next;
    });
  }

  async function confirmRelationship() {
    if (!journey || !selectedRelationshipIds.size) return;
    setStatus("loading");
    setError("");
    try {
      const nextJourney = await confirmJourneyRelationship(
        journey.journey_id,
        Array.from(selectedRelationshipIds),
        suggestions?.suggestions
          .filter((item) => !selectedRelationshipIds.has(item.suggestion_id))
          .map((item) => item.suggestion_id) ?? [],
        anchorLogId,
      );
      setJourney(nextJourney);
      setNotice(tr("Files connected", "Dateien verbunden"));
      setStatus("confirmed");
    } catch (nextError) {
      setStatus("ready");
      setError(readUiError(nextError));
    }
  }

  async function reuseRecipe(recipeId: string) {
    if (!journey) return;
    setStatus("loading");
    setError("");
    try {
      const nextJourney = await applyJourneyRecipe(journey.journey_id, recipeId);
      setJourney(nextJourney);
      setNotice(tr("Setup applied", "Einrichtung übernommen"));
      setStatus("confirmed");
    } catch (nextError) {
      setStatus("ready");
      setError(readUiError(nextError));
    }
  }

  async function undoLastChange() {
    if (!journey) return;
    setError("");
    try {
      const restored = await undoJourney(journey.journey_id);
      setJourney(restored);
      setNotice("");
      setStatus(restored.status === "review_relationships" ? "ready" : "confirmed");
    } catch (nextError) {
      setError(readUiError(nextError));
    }
  }

  return (
    <section className="journey-builder">
      <div className="hero-copy">
        <p className="eyebrow">{tr("Combine files", "Dateien verbinden")}</p>
        <h2>{tr("Bring related business files together", "Zusammengehörige Geschäftsdateien verbinden")}</h2>
        <p>{tr(
          "Add the files you already use. Traceory suggests what belongs together and asks before making changes.",
          "Fügen Sie Ihre vorhandenen Dateien hinzu. Traceory schlägt Verbindungen vor und fragt vor jeder Änderung.",
        )}</p>
      </div>

      <section className="journey-progress" aria-label={tr("Journey progress", "Journey-Fortschritt")}>
        <span className={files.length >= 2 ? "done" : ""}>{tr("1. Files added", "1. Dateien hinzugefügt")}</span>
        <span className={journey?.confirmed_relationship || journey?.confirmed_relationships.length ? "done" : ""}>{tr("2. Connection checked", "2. Verbindung geprüft")}</span>
        <span className={journey?.status === "steps_confirmed" || journey?.status === "built" ? "done" : ""}>{tr("3. Ready to explore", "3. Bereit zur Analyse")}</span>
      </section>

      <section className="panel journey-upload">
        {journey ? (
          <div className="journey-files-ready">
            <span className="journey-file-icon"><CheckCircle2 size={20} /></span>
            <div>
              <strong>{tr(`${files.length} files added`, `${files.length} Dateien hinzugefügt`)}</strong>
              <span>{files.map((file) => file.name).join(" · ")}</span>
            </div>
            <button className="ghost" onClick={() => selectFiles(null)} type="button">{tr("Change files", "Dateien ändern")}</button>
          </div>
        ) : (
          <>
            <div>
              <p className="eyebrow">{tr("Add files", "Dateien hinzufügen")}</p>
              <h3>{tr("Choose the files that describe one business journey", "Dateien für einen Geschäftsablauf auswählen")}</h3>
              <p className="muted">{tr(
                "Add 2 to 10 CSV or XLSX files. Traceory will suggest how they fit together.",
                "Fügen Sie 2 bis 10 CSV- oder XLSX-Dateien hinzu. Traceory schlägt passende Verbindungen vor.",
              )}</p>
            </div>
            <label
              className={`drop-target compact${dragging ? " dragging" : ""}`}
              onDragEnter={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDragOver={(event) => event.preventDefault()}
              onDrop={dropFiles}
            >
              <strong>{files.length ? tr(`${files.length} files ready`, `${files.length} Dateien bereit`) : tr("Drop related files here", "Zusammengehörige Dateien hier ablegen")}</strong>
              <span>{files.length ? files.map((file) => file.name).join(" · ") : tr("Or click to browse. Your original files stay unchanged.", "Oder zum Auswählen klicken. Ihre Originaldateien bleiben unverändert.")}</span>
              <input
                accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                multiple
                onChange={(event) => selectFiles(event.target.files)}
                type="file"
              />
            </label>
            <button disabled={files.length < 2 || status === "loading"} onClick={() => void inspectRelationship()} type="button">
              {status === "loading" ? tr("Checking how these files fit together...", "Verbindungen zwischen den Dateien werden geprüft...") : tr("Review files", "Dateien prüfen")}
            </button>
          </>
        )}
      </section>

      {error && <ErrorMessage message={error} />}
      {notice && journey?.undo_available && (
        <div className="journey-change-notice" role="status">
          <CheckCircle2 size={18} />
          <span>{notice}</span>
          <button className="ghost" onClick={() => void undoLastChange()} type="button">
            <RotateCcw size={16} /> {tr("Undo", "Rückgängig")}
          </button>
        </div>
      )}
      {compatibleRecipes.length > 0 && journey?.status === "review_relationships" && (
        <section className="panel journey-recipes">
          <div>
            <p className="eyebrow">{tr("Saved setup", "Gespeicherte Einrichtung")}</p>
            <h3>{tr("These files look like a setup you used before", "Diese Dateien passen zu einer früheren Einrichtung")}</h3>
            <p className="muted">{tr(
              "Reuse it to skip the connection checks and continue where you left off.",
              "Verwenden Sie sie erneut und überspringen Sie die Verbindungsprüfung.",
            )}</p>
          </div>
          <div className="journey-recipe-list">
            {compatibleRecipes.map((option) => (
              <article key={option.recipe.recipe_id}>
                <div>
                  <strong>{option.recipe.name}</strong>
                  <small>{tr("Ready to use with these files", "Für diese Dateien bereit")}</small>
                </div>
                <button
                  disabled={status === "loading"}
                  onClick={() => void reuseRecipe(option.recipe.recipe_id)}
                  type="button"
                >
                  {tr("Use previous setup", "Vorherige Einrichtung verwenden")}
                </button>
              </article>
            ))}
          </div>
          {incompatibleRecipes.length > 0 && (
            <details className="journey-incompatible-recipes">
              <summary>{tr(
                `${incompatibleRecipes.length} other saved setup${incompatibleRecipes.length === 1 ? "" : "s"} need review`,
                `${incompatibleRecipes.length} weitere gespeicherte Einrichtung${incompatibleRecipes.length === 1 ? "" : "en"} muss geprüft werden`,
              )}</summary>
              {incompatibleRecipes.map((option) => (
                <p key={option.recipe.recipe_id}><strong>{option.recipe.name}:</strong> {option.reasons.join(" ")}</p>
              ))}
            </details>
          )}
          {!suggestions && (
            <button
              className="ghost"
              disabled={status === "loading"}
              onClick={() => {
                setStatus("loading");
                void loadRelationships(journey.journey_id)
                  .then(() => setStatus("ready"))
                  .catch((nextError) => {
                    setStatus("ready");
                    setError(readUiError(nextError));
                  });
              }}
              type="button"
            >
              {tr("Check different connections instead", "Stattdessen andere Verbindungen prüfen")}
            </button>
          )}
        </section>
      )}
      {suggestions && !visibleRelationships.length && (
        <section className="panel">
          <h3>{tr("No clear connection found", "Keine eindeutige Verbindung gefunden")}</h3>
          <p className="muted">{suggestions.warnings.join(" ")}</p>
        </section>
      )}
      {activeRelationship && suggestions && journey?.status === "review_relationships" && (
        <section className="journey-data-workbench">
          <div className="panel journey-relationship-board">
            <div className="journey-workbench-heading">
              <div>
                <p className="eyebrow">{tr("File workspace", "Datei-Workspace")}</p>
                <h3>{suggestions.files.length} {tr("files in this workspace", "Dateien in diesem Workspace")}</h3>
              </div>
              <button className="ghost" onClick={() => {
                setSuggestions(null);
                setJourney(null);
                setFiles([]);
                setAnchorLogId(null);
              }} type="button">{tr("Start over", "Neu beginnen")}</button>
            </div>
            <div className="journey-file-canvas">
              {suggestions.files.map((file) => {
                const connected = Array.from(selectedRelationshipIds).some((id) => {
                  const item = suggestions.suggestions.find((suggestion) => suggestion.suggestion_id === id);
                  return Boolean(item && (item.left_log_id === file.log_id || item.right_log_id === file.log_id));
                });
                return (
                  <article className={`journey-file-card${connected ? " connected" : ""}${anchorLogId === file.log_id ? " anchor" : ""}`} key={file.log_id}>
                    <span className="journey-file-icon"><FileText size={20} /></span>
                    <div>
                      <div className="journey-file-title">
                        <strong>{file.likely_role}</strong>
                        {anchorLogId === file.log_id && <span>{tr("Item file", "Vorgangsdatei")}</span>}
                      </div>
                      <p>{file.filename}</p>
                      <div className="journey-file-facts">
                        <span>{file.row_count.toLocaleString()} {tr("rows", "Zeilen")}</span>
                        <span>{file.column_count} {tr("columns", "Spalten")}</span>
                      </div>
                      <div className="journey-column-chips">
                        {file.columns.slice(0, 3).map((column) => <span key={column}>{column}</span>)}
                        {file.columns.length > 3 && <span>+{file.columns.length - 3}</span>}
                      </div>
                      <button
                        className="ghost"
                        disabled={!connected}
                        onClick={() => setAnchorLogId(file.log_id)}
                        type="button"
                      >
                        {anchorLogId === file.log_id
                          ? tr("Used to define items", "Definiert die Vorgänge")
                          : tr("Use this file to define items", "Diese Datei für Vorgänge verwenden")}
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
            <div className="journey-connection-list">
              <h4>{tr("Possible connections", "Mögliche Verbindungen")}</h4>
              {suggestions.unsafe_suggestions.length > 0 && (
                <p className="relationship-warning">{tr(
                  `${suggestions.unsafe_suggestions.length} possible connection(s) are hidden because they could duplicate items.`,
                  `${suggestions.unsafe_suggestions.length} mögliche Verbindung(en) sind ausgeblendet, weil sie Fälle duplizieren könnten.`,
                )}</p>
              )}
              {visibleRelationships.map((item) => {
                const selected = selectedRelationshipIds.has(item.suggestion_id);
                const confidence = Math.round(Math.min(item.left_match_rate, item.right_match_rate) * 100);
                return (
                  <button
                    className={`journey-connection-card${activeRelationship.suggestion_id === item.suggestion_id ? " active" : ""}`}
                    key={item.suggestion_id}
                    onClick={() => setActiveRelationshipId(item.suggestion_id)}
                    type="button"
                  >
                    <span
                      className={`connection-toggle${selected ? " selected" : ""}`}
                      onClick={(event) => {
                        event.stopPropagation();
                        toggleRelationship(item.suggestion_id);
                      }}
                    >{selected ? "✓" : "+"}</span>
                    <span className="connection-route"><b>{item.left_filename}</b><small>{item.left_column}</small></span>
                    <span className="connection-arrow">↔</span>
                    <span className="connection-route"><b>{item.right_filename}</b><small>{item.right_column}</small></span>
                    <span className="connection-confidence">{confidence}%</span>
                  </button>
                );
              })}
            </div>
          </div>
          <aside className="panel relationship-review journey-connection-inspector">
          <div className="relationship-heading">
            <div>
              <p className="eyebrow">{tr("Suggested match", "Vorgeschlagene Verbindung")}</p>
              <h3>{tr("Do these files belong together?", "Gehören diese Dateien zusammen?")}</h3>
              <p className="muted">{activeRelationship.left_filename} ↔ {activeRelationship.right_filename}</p>
            </div>
            <span className={`relationship-state ${status === "confirmed" ? "confirmed" : ""}`}>
              {status === "confirmed" ? tr("Confirmed", "Bestätigt") : tr("Suggested", "Vorgeschlagen")}
            </span>
          </div>
          <p>{tr(
            `${activeRelationship.matched_distinct_count.toLocaleString()} references appear in both files.`,
            `${activeRelationship.matched_distinct_count.toLocaleString()} Referenzen kommen in beiden Dateien vor.`,
          )}</p>
          <details className="journey-connection-details">
            <summary>{tr("Why Traceory suggested this", "Warum Traceory dies vorschlägt")}</summary>
            <div className="relationship-metrics">
              <Metric label={tr("Found in both", "In beiden gefunden")} value={activeRelationship.matched_distinct_count.toLocaleString()} />
              <Metric label={tr("Only in first file", "Nur in erster Datei")} value={activeRelationship.unmatched_left_distinct_count.toLocaleString()} />
              <Metric label={tr("Only in second file", "Nur in zweiter Datei")} value={activeRelationship.unmatched_right_distinct_count.toLocaleString()} />
              <Metric label={tr("Repeated rows", "Wiederholte Zeilen")} value={(activeRelationship.duplicate_left_rows + activeRelationship.duplicate_right_rows).toLocaleString()} />
            </div>
            <ul className="relationship-rationale">
              {activeRelationship.rationale.map((reason) => <li key={reason}>{reason}</li>)}
            </ul>
            {(activeRelationship.unmatched_left_examples.length > 0 || activeRelationship.unmatched_right_examples.length > 0) && (
              <div className="relationship-examples">
                <span><b>{tr("First file examples", "Beispiele aus erster Datei")}:</b> {activeRelationship.unmatched_left_examples.join(", ") || "—"}</span>
                <span><b>{tr("Second file examples", "Beispiele aus zweiter Datei")}:</b> {activeRelationship.unmatched_right_examples.join(", ") || "—"}</span>
              </div>
            )}
          </details>
          <button className="ghost" onClick={() => toggleRelationship(activeRelationship.suggestion_id)} type="button">
            {selectedRelationshipIds.has(activeRelationship.suggestion_id) ? tr("Do not use this connection", "Diese Verbindung nicht verwenden") : tr("Use this connection", "Diese Verbindung verwenden")}
          </button>
          <button disabled={status === "loading" || status === "confirmed" || !selectedRelationshipIds.size} onClick={() => void confirmRelationship()} type="button">
            {status === "confirmed" ? tr("Connections saved", "Verbindungen gespeichert") : tr(`Use ${selectedRelationshipIds.size} selected connection${selectedRelationshipIds.size === 1 ? "" : "s"}`, `${selectedRelationshipIds.size} ausgewählte Verbindung${selectedRelationshipIds.size === 1 ? "" : "en"} verwenden`)}
          </button>
          <p className="muted">{tr(
            "Connections you do not select will be saved as rejected suggestions.",
            "Nicht ausgewählte Verbindungen werden als abgelehnte Vorschläge gespeichert.",
          )}</p>
          </aside>
        </section>
      )}
      {journey && Boolean(journey.confirmed_relationship || journey.confirmed_relationships.length) && journey.status !== "review_relationships" && (
        <section className="panel journey-stage-summary">
          <CheckCircle2 size={20} />
          <div>
            <strong>{tr("File connection confirmed", "Dateiverbindung bestätigt")}</strong>
            <span>{tr(
              `${journey.confirmed_relationships.length || 1} connection${journey.confirmed_relationships.length === 1 ? "" : "s"} will be used`,
              `${journey.confirmed_relationships.length || 1} Verbindung${journey.confirmed_relationships.length === 1 ? "" : "en"} wird verwendet`,
            )}</span>
          </div>
        </section>
      )}
      {journey?.status === "relationship_confirmed" && !journey.warnings_reviewed && (
        <JourneyInvestigation journey={journey} onJourneyChange={(next) => {
          setJourney(next);
          setNotice(tr("Review complete", "Prüfung abgeschlossen"));
        }} />
      )}
      {journey?.status === "relationship_confirmed" && journey.warnings_reviewed && (
        <JourneyStepBuilder journey={journey} onJourneyChange={(next) => {
          setJourney(next);
          setNotice(tr("Steps confirmed", "Schritte bestätigt"));
        }} />
      )}
      {journey && (journey.status === "steps_confirmed" || journey.status === "built") && (
        <JourneyReveal
          journey={journey}
          onJourneyChange={setJourney}
          onOpenLog={openUploadedLog}
        />
      )}

    </section>
  );
}

function JourneyReveal({
  journey,
  onJourneyChange,
  onOpenLog,
}: {
  journey: JourneyRecord;
  onJourneyChange: (journey: JourneyRecord) => void;
  onOpenLog: (logId: string) => Promise<void>;
}) {
  const [loading, setLoading] = useState(false);
  const [recipeSaved, setRecipeSaved] = useState(Boolean(journey.applied_recipe_id));
  const [error, setError] = useState("");

  async function build() {
    setLoading(true);
    setError("");
    try {
      onJourneyChange(await buildJourney(journey.journey_id));
    } catch (nextError) {
      setError(readUiError(nextError));
    } finally {
      setLoading(false);
    }
  }

  async function saveRecipe() {
    setLoading(true);
    setError("");
    try {
      await saveJourneyRecipe(journey.journey_id);
      setRecipeSaved(true);
    } catch (nextError) {
      setError(readUiError(nextError));
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="panel journey-reveal">
      <div>
        <p className="eyebrow">{tr("Process view", "Prozessansicht")}</p>
        <h3>{journey.generated_log_id
          ? tr("Your process view is ready", "Ihre Prozessansicht ist bereit")
          : tr("Create the process view", "Prozessansicht erstellen")}</h3>
        <p className="muted">{tr(
          "Traceory will combine the confirmed steps into a new analysis. Your original files stay unchanged.",
          "Traceory verbindet die bestätigten Schritte für eine neue Analyse. Ihre Originaldateien bleiben unverändert.",
        )}</p>
      </div>
      {error && <ErrorMessage message={error} />}
      {journey.first_finding && (
        <div className="first-finding">
          <Sparkles size={18} />
          <div>
            <span>{tr("First observed finding", "Erste beobachtete Erkenntnis")}</span>
            <strong>{journey.first_finding}</strong>
          </div>
        </div>
      )}
      <div className="journey-reveal-actions">
        {journey.generated_log_id ? (
          <button onClick={() => void onOpenLog(journey.generated_log_id!)} type="button">
            {tr("Open process map", "Prozesskarte öffnen")}
          </button>
        ) : (
          <button disabled={loading} onClick={() => void build()} type="button">
            {loading ? tr("Building the journey...", "Journey wird erstellt...") : tr("Build journey", "Journey erstellen")}
          </button>
        )}
        <button className="ghost" disabled={loading || recipeSaved} onClick={() => void saveRecipe()} type="button">
          <Save size={16} /> {recipeSaved ? tr("Setup saved", "Einrichtung gespeichert") : tr("Save setup for next time", "Einrichtung speichern")}
        </button>
      </div>
    </section>
  );
}

function JourneyInvestigation({
  journey,
  onJourneyChange,
}: {
  journey: JourneyRecord;
  onJourneyChange: (journey: JourneyRecord) => void;
}) {
  const relationships = journey.confirmed_relationships.length
    ? journey.confirmed_relationships
    : journey.confirmed_relationship
      ? [journey.confirmed_relationship]
      : [];
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  if (!relationships.length) return null;

  async function markReviewed() {
    setLoading(true);
    setError("");
    try {
      onJourneyChange(await markJourneyInvestigationReviewed(journey.journey_id));
    } catch (nextError) {
      setError(readUiError(nextError));
    } finally {
      setLoading(false);
    }
  }

  const tasks = [
    {
      label: tr("Source references without a match", "Quellreferenzen ohne Treffer"),
      count: relationships.reduce((sum, item) => sum + item.unmatched_left_distinct_count, 0),
      examples: relationships.flatMap((item) => item.unmatched_left_examples).slice(0, 5),
    },
    {
      label: tr("Related references without a match", "Verknüpfte Referenzen ohne Treffer"),
      count: relationships.reduce((sum, item) => sum + item.unmatched_right_distinct_count, 0),
      examples: relationships.flatMap((item) => item.unmatched_right_examples).slice(0, 5),
    },
    {
      label: tr("Additional rows sharing a reference", "Zusätzliche Zeilen mit gleicher Referenz"),
      count: relationships.reduce(
        (sum, item) => sum + item.duplicate_left_rows + item.duplicate_right_rows,
        0,
      ),
      examples: [],
    },
  ];
  return (
    <section className="panel journey-investigation">
      <div>
        <p className="eyebrow">{tr("Review before building", "Vor dem Erstellen prüfen")}</p>
        <h3>{tr("A few records need attention", "Einige Datensätze benötigen Aufmerksamkeit")}</h3>
        <p className="muted">{tr(
          "These records stay in the source files and do not block the journey. Matching already ignores surrounding spaces and letter case.",
          "Diese Datensätze bleiben in den Quelldateien und blockieren die Journey nicht. Leerzeichen und Groß-/Kleinschreibung werden beim Abgleich bereits normalisiert.",
        )}</p>
      </div>
      <div className="investigation-tasks">
        {tasks.map((task) => (
          <article key={task.label}>
            <span>{task.label}</span>
            <strong>{task.count.toLocaleString()}</strong>
            <small>{task.examples.length ? task.examples.join(", ") : tr("Inspect repeated matches", "Wiederholte Treffer prüfen")}</small>
          </article>
        ))}
      </div>
      {error && <ErrorMessage message={error} />}
      <button className="ghost" disabled={loading || journey.warnings_reviewed} onClick={() => void markReviewed()} type="button">
        {journey.warnings_reviewed ? tr("Review noted", "Prüfung vermerkt") : tr("Mark as reviewed", "Als geprüft markieren")}
      </button>
    </section>
  );
}

function JourneyStepBuilder({
  journey,
  onJourneyChange,
}: {
  journey: JourneyRecord;
  onJourneyChange: (journey: JourneyRecord) => void;
}) {
  const [preview, setPreview] = useState<JourneyStepPreviewResponse | null>(null);
  const [steps, setSteps] = useState<JourneyStep[]>(journey.confirmed_steps);
  const [loading, setLoading] = useState(!journey.confirmed_steps.length);
  const [error, setError] = useState("");

  useEffect(() => {
    if (journey.confirmed_steps.length) {
      setPreview({
        journey_id: journey.journey_id,
        case_id: null,
        steps: journey.confirmed_steps,
        events: journey.example_journey,
        warnings: [],
      });
      return;
    }
    getJourneyStepSuggestions(journey.journey_id)
      .then((result) => {
        setSteps(result.steps);
        setPreview(result);
      })
      .catch((nextError) => setError(readUiError(nextError)))
      .finally(() => setLoading(false));
  }, [journey.journey_id]);

  async function updateSteps(next: JourneyStep[]) {
    setSteps(next);
    setLoading(true);
    setError("");
    try {
      setPreview(await previewJourneySteps(journey.journey_id, next));
    } catch (nextError) {
      setError(readUiError(nextError));
    } finally {
      setLoading(false);
    }
  }

  function changeStep(index: number, patch: Partial<JourneyStep>) {
    void updateSteps(steps.map((step, itemIndex) => (
      itemIndex === index ? { ...step, ...patch } : step
    )));
  }

  function moveStep(index: number, offset: -1 | 1) {
    const target = index + offset;
    if (target < 0 || target >= steps.length) return;
    const next = [...steps];
    [next[index], next[target]] = [next[target], next[index]];
    void updateSteps(next);
  }

  async function confirmSteps() {
    setLoading(true);
    setError("");
    try {
      onJourneyChange(await confirmJourneySteps(journey.journey_id, steps));
    } catch (nextError) {
      setError(readUiError(nextError));
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="panel step-builder">
      <div>
        <p className="eyebrow">{tr("3. Shape the journey", "3. Journey gestalten")}</p>
        <h3>{tr("Review proposed process steps", "Vorgeschlagene Prozessschritte prüfen")}</h3>
        <p className="muted">{tr(
          "Rename, reorder, or exclude steps. The example below is recalculated from one matched business object.",
          "Benennen, sortieren oder entfernen Sie Schritte. Das Beispiel wird aus einem passenden Geschäftsobjekt neu berechnet.",
        )}</p>
      </div>
      {loading && !preview ? <LoadingPanel title={tr("Finding dated steps", "Datierte Schritte werden gesucht")} text={tr("Reading the connected files.", "Verbundene Dateien werden gelesen.")} /> : (
        <div className="step-editor">
          {steps.map((step, index) => (
            <article className={step.included ? "journey-step-row" : "journey-step-row excluded"} key={step.step_id}>
              <input
                aria-label={tr(`Include ${step.activity_name}`, `${step.activity_name} einschließen`)}
                checked={step.included}
                onChange={(event) => changeStep(index, { included: event.target.checked })}
                type="checkbox"
              />
              <label>
                <span>{step.source_filename} · {step.timestamp_column}</span>
                <input
                  aria-label={tr("Step name", "Schrittname")}
                  onBlur={(event) => changeStep(index, { activity_name: event.target.value.trim() || step.activity_name })}
                  defaultValue={step.activity_name}
                />
              </label>
              <div className="step-order-buttons">
                <button className="ghost" disabled={index === 0} onClick={() => moveStep(index, -1)} title={tr("Move earlier", "Nach oben")} type="button"><ChevronUp size={17} /></button>
                <button className="ghost" disabled={index === steps.length - 1} onClick={() => moveStep(index, 1)} title={tr("Move later", "Nach unten")} type="button"><ChevronDown size={17} /></button>
              </div>
            </article>
          ))}
        </div>
      )}
      {error && <ErrorMessage message={error} />}
      {preview && (
        <section className="journey-example">
          <div>
            <strong>{tr("Example journey", "Beispiel-Journey")}</strong>
            <span>{preview.case_id ? `${tr("Item", "Vorgang")}: ${preview.case_id}` : tr("No example available", "Kein Beispiel verfügbar")}</span>
          </div>
          <ol>
            {preview.events.map((event, index) => (
              <li key={`${event.step_id}-${event.timestamp}-${index}`}>
                <span>{index + 1}</span>
                <div>
                  <strong>{event.activity_name}</strong>
                  <small>{formatShortDateTime(event.timestamp)} · {event.source_filename}</small>
                </div>
              </li>
            ))}
          </ol>
          {preview.warnings.map((warning) => <p className="muted" key={warning}>{warning}</p>)}
        </section>
      )}
      <button
        disabled={loading || (preview?.events.length ?? 0) < 2 || journey.status === "steps_confirmed"}
        onClick={() => void confirmSteps()}
        type="button"
      >
        {journey.status === "steps_confirmed" ? tr("Steps confirmed", "Schritte bestätigt") : tr("Confirm journey steps", "Journey-Schritte bestätigen")}
      </button>
    </section>
  );
}
