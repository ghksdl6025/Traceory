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
import { formatBytes } from "../adapters/artifactAdapter";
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

import { ActiveFilterSummary } from "./WorkbenchAnalysis";
import { AgentQuestionBox, ErrorMessage, PageIntro, Table, readUiError } from "./WorkbenchUi";

export function AgentScreen() {
  const {
    phase,
    activeLog,
    activeRun,
    runtimeError,
    pollingError,
    conversation,
    cases,
    caseFilterContext,
    askAgent,
    setScreen,
  } = useWorkbench();
  const feedRef = useRef<HTMLDivElement | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);
  const running = phase === "queued" || phase === "running";
  const error = runtimeError || pollingError || activeRun?.error?.message;

  useEffect(() => {
    const feed = feedRef.current;
    if (feed) feed.scrollTo({ top: feed.scrollHeight, behavior: "smooth" });
  }, [conversation.length, phase, error]);

  return (
    <div className="agent-workspace">
      <section className="agent-chat-surface">
        <header className="agent-chat-header">
          <div className="agent-identity">
            <span className="agent-avatar"><Bot size={22} strokeWidth={1.8} /></span>
            <div>
              <span>{tr("PROCESS COPILOT", "PROZESS-COPILOT")}</span>
              <h2>{tr("Process Analyst", "Prozessanalyst")}</h2>
              <p>{tr("Answers grounded in the active event log", "Antworten auf Grundlage des aktiven Event Logs")}</p>
            </div>
          </div>
          <div className="agent-header-actions">
            <span className="agent-scope-pill">
              <Database size={15} />
              {cases ? `${cases.filtered_cases.toLocaleString(localeTag())} ${tr("cases in scope", "Fälle im Umfang")}` : tr("Loading scope", "Umfang wird geladen")}
            </span>
            {activeRun && (
              <button className="ghost compact-icon-button" onClick={() => setScreen("artifacts")} title={tr("Open run files", "Analysedateien öffnen")} type="button">
                <FolderOpen size={17} />
                {tr("Run files", "Analysedateien")}
              </button>
            )}
          </div>
        </header>

        <div className={`agent-conversation-feed ${conversation.length ? "" : "empty"}`} ref={feedRef}>
          {!conversation.length && !running && (
            <AgentWelcome onPrompt={askAgent} processName={activeLog?.process_context?.summary} />
          )}

          {conversation.map((message, index) => (
            <div className={`agent-message-row ${message.role}`} key={`${message.role}-${index}-${message.runId ?? ""}`}>
              {message.role === "assistant" && <span className="message-avatar"><Bot size={17} /></span>}
              <article className="agent-message">
                <span className="message-author">{message.role === "user" ? tr("You", "Sie") : tr("Process Analyst", "Prozessanalyst")}</span>
                <p>{message.text}</p>
                {message.role === "assistant" && message.runId && (
                  <span className="message-result-status"><CheckCircle2 size={14} /> {tr("Analysis complete", "Analyse abgeschlossen")}</span>
                )}
              </article>
            </div>
          ))}

          {running && (
            <div className="agent-message-row assistant">
              <span className="message-avatar active"><LoaderCircle size={17} /></span>
              <article className="agent-activity-card">
                <div>
                  <strong>{phase === "queued" ? tr("Preparing your analysis", "Analyse wird vorbereitet") : tr("Analyzing your process", "Ihr Prozess wird analysiert")}</strong>
                  <span>
                    {phase === "queued"
                      ? tr("Setting up the run and analysis scope.", "Analyse und Umfang werden vorbereitet.")
                      : tr("Collecting evidence and coordinating specialists.", "Evidenz wird gesammelt und Spezialisten werden koordiniert.")}
                  </span>
                </div>
                <div className="agent-activity-steps" aria-label={tr("Analysis in progress", "Analyse läuft")}>
                  <span className={phase === "queued" ? "active" : "done"}>{tr("Plan", "Plan")}</span>
                  <span className={phase === "running" ? "active" : ""}>{tr("Evidence", "Evidenz")}</span>
                  <span>{tr("Answer", "Antwort")}</span>
                </div>
              </article>
            </div>
          )}

          {error && (
            <div className="agent-message-row assistant error">
              <span className="message-avatar"><Bot size={17} /></span>
              <article className="agent-message">
                <span className="message-author">{tr("Analysis interrupted", "Analyse unterbrochen")}</span>
                <ErrorMessage message={error} />
              </article>
            </div>
          )}
          <div ref={endRef} />
        </div>

        <AgentQuestionBox />
      </section>

      <RightAgentPanel />
    </div>
  );
}

function AgentWelcome({ onPrompt, processName }: { onPrompt: (prompt: string) => void; processName?: string | null }) {
  const prompts = getAppLocale() === "de"
    ? [
        ["Verzögerungen finden", "Was sind die wichtigsten Engpässe?"],
        ["Nacharbeit prüfen", "Wo tritt Nacharbeit auf?"],
        ["Verbesserungen priorisieren", "Welche Schritte sollten wir zuerst verbessern?"],
        ["Automatisierung prüfen", "Was könnte sicher automatisiert werden?"],
      ]
    : [
        ["Find delays", "What are the main bottlenecks?"],
        ["Inspect rework", "Where does rework appear?"],
        ["Prioritize improvements", "Which steps should we improve first?"],
        ["Explore automation", "What could be safely automated?"],
      ];

  return (
    <div className="agent-welcome">
      <span className="welcome-icon"><Sparkles size={24} /></span>
      <h3>{tr("What would you like to understand?", "Was möchten Sie verstehen?")}</h3>
      <p>{processName || tr("Ask about flow, delays, rework, cases, policy, or safe next actions.", "Fragen Sie nach Ablauf, Verzögerungen, Nacharbeit, Fällen, Richtlinien oder sicheren nächsten Schritten.")}</p>
      <div className="agent-starter-grid">
        {prompts.map(([label, prompt]) => (
          <button className="agent-starter" key={prompt} onClick={() => onPrompt(prompt)} type="button">
            <strong>{label}</strong>
            <span>{prompt}</span>
            <ArrowUp size={16} />
          </button>
        ))}
      </div>
    </div>
  );
}

function DocumentPanel() {
  const { activeLog } = useWorkbench();
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [status, setStatus] = useState("");

  useEffect(() => {
    if (!activeLog) return;
    void listDocuments(activeLog.log_id).then(setDocuments).catch((error) => setStatus(readUiError(error)));
  }, [activeLog?.log_id]);

  async function add(file: File | undefined) {
    if (!activeLog || !file) return;
    setStatus(tr("Adding document...", "Dokument wird hinzugefügt..."));
    try {
      await uploadDocument(activeLog.log_id, file);
      setDocuments(await listDocuments(activeLog.log_id));
      setStatus(tr("Available to the policy specialist.", "Für den Richtlinienspezialisten verfügbar."));
    } catch (error) {
      setStatus(readUiError(error));
    }
  }

  async function remove(documentId: string) {
    if (!activeLog) return;
    await deleteDocument(activeLog.log_id, documentId);
    setDocuments(await listDocuments(activeLog.log_id));
  }

  return (
    <section className="agent-side-section knowledge-section">
      <header className="agent-side-heading">
        <div><FileText size={17} /><h3>{tr("Knowledge", "Wissensbasis")}</h3></div>
        <label className="side-icon-button" title={tr("Add process document", "Prozessdokument hinzufügen")}>
          <FilePlus2 size={17} />
          <span className="sr-only">{tr("Add document", "Dokument hinzufügen")}</span>
          <input accept=".md,.txt,.pdf,text/markdown,text/plain,application/pdf" onChange={(event) => void add(event.target.files?.[0])} type="file" />
        </label>
      </header>
      <p className="agent-side-copy">{tr("Policies, SOPs, and SLAs. PDF text is extracted once and cached locally; only relevant passages are sent to the agent.", "Richtlinien, SOPs und SLAs. PDF-Text wird einmal extrahiert und lokal zwischengespeichert; nur relevante Abschnitte werden an den Agenten gesendet.")}</p>
      {documents.length ? (
        <ul className="knowledge-list">
          {documents.map((document) => (
            <li key={document.document_id}>
              <FileText size={15} />
              <span title={document.filename}>{document.filename}</span>
              <button aria-label={tr(`Remove ${document.filename}`, `${document.filename} entfernen`)} className="text-button" onClick={() => void remove(document.document_id)} type="button">{tr("Remove", "Entfernen")}</button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="agent-side-empty">{tr("No supporting documents", "Keine unterstützenden Dokumente")}</p>
      )}
      {status && <p className="agent-side-status">{status}</p>}
    </section>
  );
}

export function ArtifactsScreen() {
  const { activeLog, activeRun, artifacts, artifactsStatus, artifactsError, retryArtifacts } = useWorkbench();

  return (
    <div className="screen-grid">
      <section className="panel">
        <PageIntro title={tr("Evidence used", "Verwendete Nachweise")} description={tr("See what the answer was based on. Technical files remain available when you need them.", "Sehen Sie, worauf die Antwort basiert. Technische Dateien bleiben bei Bedarf verfügbar.")} />
        {activeRun ? (
          <div className="evidence-summary">
            <div><span>{tr("Question", "Frage")}</span><strong>{activeRun.question}</strong></div>
            <div><span>{tr("Event log", "Event Log")}</span><strong>{activeLog?.original_filename ?? activeRun.log_id}</strong></div>
            <div><span>{tr("Result", "Ergebnis")}</span><strong>{runStatusLabel(activeRun)}</strong></div>
          </div>
        ) : <p className="muted">{tr("Ask the agent a question to create evidence files.", "Stellen Sie dem Agenten eine Frage, um Nachweisdateien zu erstellen.")}</p>}
      </section>
      {artifactsStatus === "loading" && <section className="panel">{tr("Loading artifacts...", "Analysedateien werden geladen...")}</section>}
      {artifactsError && <ErrorMessage message={artifactsError} onRetry={retryArtifacts} />}
      <section className="panel">
        <h3>{tr("Supporting files", "Nachweisdateien")}</h3>
        {artifacts.length ? (
          <div className="evidence-file-list">
            {artifacts.map((artifact) => (
              <article key={artifact.artifact_id}>
                <FileText size={18} />
                <div>
                  <strong>{artifact.filename}</strong>
                  <span>{artifactPurpose(artifact.filename, artifact.description)}</span>
                </div>
                <span>{formatBytes(artifact.size_bytes)}</span>
                <a href={artifactUrl(artifact.run_id, artifact.artifact_id)}>{tr("Open", "Öffnen")}</a>
              </article>
            ))}
          </div>
        ) : (
          <p className="muted">{tr("No artifacts available for the active run.", "Für die aktive Analyse sind keine Dateien verfügbar.")}</p>
        )}
      </section>
    </div>
  );
}

function artifactPurpose(filename: string, description?: string | null): string {
  if (description) return description;
  if (filename === "analysis_input.csv") return tr("Event rows used for this answer", "Für diese Antwort verwendete Ereignisse");
  if (filename === "run.json") return tr("Question, status, and answer metadata", "Frage, Status und Antwortdaten");
  if (filename.endsWith(".jsonl")) return tr("Step-by-step analysis trace", "Schrittweiser Analyseverlauf");
  return tr("Supporting analysis file", "Unterstützende Analysedatei");
}

function RightAgentPanel() {
  const {
    activeLog,
    activeRun,
    phase,
    cases,
    caseFilterContext,
    approval,
    approvalStatus,
    approvalError,
    submitApprovalDecision,
    toolProposal,
    toolProposalStatus,
    toolProposalError,
    submitToolProposalDecision,
    setScreen,
  } = useWorkbench();

  return (
    <aside className="agent-context-panel">
      <header className="agent-context-header">
        <span>{tr("CONTEXT", "KONTEXT")}</span>
        <h2>{tr("Analysis workspace", "Analysebereich")}</h2>
      </header>

      <section className="agent-side-section">
        <div className="agent-side-heading">
          <div><Database size={17} /><h3>{tr("Dataset", "Datensatz")}</h3></div>
        </div>
        <strong className="dataset-name" title={activeLog?.original_filename}>{activeLog?.original_filename ?? tr("No log selected", "Kein Log ausgewählt")}</strong>
        <div className="context-metrics">
          <div><span>{tr("Cases in scope", "Fälle im Umfang")}</span><strong>{cases?.filtered_cases.toLocaleString(localeTag()) ?? "..."}</strong></div>
          <div><span>Events</span><strong>{activeLog?.row_count?.toLocaleString() ?? "..."}</strong></div>
        </div>
        <ActiveFilterSummary context={caseFilterContext} />
      </section>

      <DocumentPanel />

      {activeRun && (
        <section className="agent-side-section">
          <div className="agent-side-heading">
            <div>{phase === "queued" || phase === "running" ? <LoaderCircle className="spin" size={17} /> : <CheckCircle2 size={17} />}<h3>{tr("Latest analysis", "Letzte Analyse")}</h3></div>
          </div>
          <p className="agent-side-copy">{runStatusLabel(activeRun)}</p>
          <button className="side-link-button" onClick={() => setScreen("artifacts")} type="button">
            <FolderOpen size={16} /> {tr("View evidence", "Nachweise ansehen")}
          </button>
        </section>
      )}

      {activeRun?.approval_id && (
        <section className="agent-side-section decision-section">
          <h3>{tr("Approval needed", "Freigabe erforderlich")}</h3>
          <p className="agent-side-copy">{tr("Approve a simulation only. No production action will run.", "Es wird nur eine Simulation freigegeben. Es erfolgt keine Produktivaktion.")}</p>
          <p>{tr("Status", "Status")}: <strong>{approval?.status ?? tr("pending", "ausstehend")}</strong></p>
          {approvalError && <ErrorMessage message={approvalError} />}
          <div className="stacked-actions">
            <button disabled={approvalStatus === "loading"} onClick={() => submitApprovalDecision("approve")} type="button">{tr("Approve simulation", "Simulation freigeben")}</button>
            <button className="ghost" disabled={approvalStatus === "loading"} onClick={() => submitApprovalDecision("reject")} type="button">{tr("Reject", "Ablehnen")}</button>
            <button className="text-button" disabled={approvalStatus === "loading"} onClick={() => submitApprovalDecision("skip")} type="button">{tr("Skip for now", "Vorerst überspringen")}</button>
          </div>
        </section>
      )}

      {activeRun?.tool_proposal_id && (
        <section className="agent-side-section decision-section">
          <h3>{tr("Analysis capability proposed", "Analysefunktion vorgeschlagen")}</h3>
          <p className="agent-side-copy">{tr("A missing read-only analysis capability needs review.", "Eine fehlende schreibgeschützte Analysefunktion muss geprüft werden.")}</p>
          <p>{tr("Status", "Status")}: <strong>{toolProposal?.status ?? tr("pending", "ausstehend")}</strong></p>
          {toolProposalError && <ErrorMessage message={toolProposalError} />}
          <div className="stacked-actions">
            <button disabled={toolProposalStatus === "loading"} onClick={() => submitToolProposalDecision("approve")} type="button">{tr("Approve proposal", "Vorschlag freigeben")}</button>
            <button className="ghost" disabled={toolProposalStatus === "loading"} onClick={() => submitToolProposalDecision("reject")} type="button">{tr("Reject", "Ablehnen")}</button>
            <button className="text-button" disabled={toolProposalStatus === "loading"} onClick={() => submitToolProposalDecision("skip")} type="button">{tr("Skip for now", "Vorerst überspringen")}</button>
          </div>
        </section>
      )}

      <section className="agent-side-section safety-section">
        <div className="agent-side-heading">
          <div><ShieldCheck size={17} /><h3>{tr("Simulation-safe", "Sichere Simulation")}</h3></div>
        </div>
        <p className="agent-side-copy">{tr("The analyst can inspect data and propose actions. It cannot send emails, update systems, or execute production RPA.", "Der Analyst kann Daten prüfen und Aktionen vorschlagen. Er kann keine E-Mails senden, Systeme ändern oder produktive RPA ausführen.")}</p>
      </section>
    </aside>
  );
}
