import {
  ArrowUp,
  Bot,
  CheckCircle2,
  Database,
  Download,
  FilePlus2,
  FileText,
  FolderOpen,
  LoaderCircle,
  ShieldCheck,
  Sparkles,
  TriangleAlert,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  formatArtifactDate,
  formatBytes,
  groupArtifacts,
  summarizeArtifacts,
} from "../adapters/artifactAdapter";
import {
  presentRunOutcome,
  type RunOutcomeSnapshot,
} from "../adapters/runAdapter";
import { artifactUrl } from "../api/artifacts";
import { deleteDocument, listDocuments, uploadDocument, type DocumentRecord } from "../api/documents";
import { getAppLocale, localeTag, tr } from "../locale";
import { ApprovalPanel } from "../features/approval/ApprovalPanel";
import { ToolProposalPanel } from "../features/tool-proposal/ToolProposalPanel";
import { useWorkbench } from "./WorkbenchProvider";

import { ActiveFilterSummary } from "./WorkbenchAnalysis";
import { AgentQuestionBox, ErrorMessage, PageIntro, readUiError } from "./WorkbenchUi";

export function AgentScreen() {
  const {
    phase,
    activeLog,
    activeRun,
    runtimeError,
    runRestoreStatus,
    pollingError,
    conversation,
    cases,
    askAgent,
    stopAgentRun,
    setScreen,
  } = useWorkbench();
  const feedRef = useRef<HTMLDivElement | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);
  const running = phase === "queued" || phase === "running" || phase === "cancelling";
  const error = runtimeError || pollingError;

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
              <span>TRACEORY</span>
              <h2>{tr("Ask Traceory", "Traceory fragen")}</h2>
              <p>{tr("Answers grounded in the current work file", "Antworten auf Grundlage der aktuellen Arbeitsdatei")}</p>
            </div>
          </div>
          <div className="agent-header-actions">
            <span className="agent-scope-pill">
              <Database size={15} />
              {cases ? `${cases.filtered_cases.toLocaleString(localeTag())} ${tr("items in scope", "Vorgänge im Umfang")}` : tr("Loading scope", "Umfang wird geladen")}
            </span>
            {activeRun && (
              <button className="ghost compact-icon-button" onClick={() => setScreen("artifacts")} title={tr("Open results", "Ergebnisse öffnen")} type="button">
                <FolderOpen aria-hidden="true" size={17} />
                {tr("Results", "Ergebnisse")}
              </button>
            )}
          </div>
        </header>

        <div className={`agent-conversation-feed ${conversation.length ? "" : "empty"}`} ref={feedRef}>
          {runRestoreStatus === "loading" && (
            <p aria-label={tr("Loading saved analysis", "Gespeicherte Analyse wird geladen")} className="run-restore-loading" role="status">
              <LoaderCircle className="spin" size={16} />
              {tr("Loading saved analysis…", "Gespeicherte Analyse wird geladen…")}
            </p>
          )}
          {runRestoreStatus === "restored" && (
            <p className="recovered-run-notice" role="status">
              <strong>{tr("Recovered saved analysis", "Gespeicherte Analyse wiederhergestellt")}</strong>
              <span>{tr(
                "Recovered one saved analysis from this link. Earlier chat messages were not restored.",
                "Eine gespeicherte Analyse wurde über diesen Link wiederhergestellt. Frühere Chatnachrichten wurden nicht wiederhergestellt.",
              )}</span>
            </p>
          )}
          {!conversation.length && !running && runRestoreStatus !== "loading" && (
            <AgentWelcome onPrompt={askAgent} processName={activeLog?.process_context?.summary} />
          )}

          {conversation.map((message, index) => (
            <div className={`agent-message-row ${message.role}`} key={`${message.role}-${index}-${message.runId ?? ""}`}>
              {message.role === "assistant" && <span className="message-avatar"><Bot size={17} /></span>}
              <article className="agent-message">
                <span className="message-author">{message.role === "user" ? tr("You", "Sie") : "Traceory"}</span>
                <p>{message.text}</p>
                {message.role === "assistant" && message.runOutcome && <RunOutcomeBadge run={message.runOutcome} />}
              </article>
            </div>
          ))}

          {running && (
            <div className="agent-message-row assistant">
              <span className="message-avatar active"><LoaderCircle size={17} /></span>
              <article className="agent-activity-card">
                <div>
                  <strong>
                    {phase === "queued"
                      ? tr("Preparing your analysis", "Analyse wird vorbereitet")
                      : phase === "cancelling"
                        ? tr("Stopping analysis", "Analyse wird beendet")
                        : tr("Analyzing your process", "Ihr Prozess wird analysiert")}
                  </strong>
                  <span>
                    {phase === "queued"
                      ? tr("Setting up the run and analysis scope.", "Analyse und Umfang werden vorbereitet.")
                      : phase === "cancelling"
                        ? tr("Finishing the current request safely.", "Die aktuelle Anfrage wird sicher beendet.")
                        : tr("Collecting evidence and coordinating specialists.", "Evidenz wird gesammelt und Spezialisten werden koordiniert.")}
                  </span>
                </div>
                <div className="agent-activity-steps" aria-label={tr("Analysis in progress", "Analyse läuft")}>
                  <span className={phase === "queued" ? "active" : "done"}>{tr("Plan", "Plan")}</span>
                  <span className={phase === "running" ? "active" : ""}>{tr("Evidence", "Evidenz")}</span>
                  <span>{tr("Answer", "Antwort")}</span>
                </div>
                <button className="ghost agent-cancel-run" disabled={phase === "cancelling"} onClick={() => void stopAgentRun()} type="button">
                  {phase === "cancelling" ? tr("Stopping…", "Wird beendet…") : tr("Stop analysis", "Analyse beenden")}
                </button>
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
      <p>{processName || tr("Ask about flow, delays, repeated work, items, rules, or safe next actions.", "Fragen Sie nach Ablauf, Verzögerungen, wiederholter Arbeit, Vorgängen, Regeln oder sicheren nächsten Schritten.")}</p>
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
  const outcome = presentRunOutcome(activeRun);
  const summary = summarizeArtifacts(artifacts);
  const groups = groupArtifacts(artifacts);
  const finishedAt = activeRun?.completed_at ?? activeRun?.created_at;

  return (
    <div className="screen-grid">
      <section className="panel">
        <PageIntro
          title={tr("Results", "Ergebnisse")}
          description={tr(
            "Review the files Traceory created for this question. Source-row evidence remains available under Work items.",
            "Prüfen Sie die Dateien, die Traceory bei der Verarbeitung dieser Frage erzeugt hat. Die Nachweise aus den Quelldaten bleiben unter „Fälle“ verfügbar.",
          )}
        />
      </section>
      {activeRun && (
        <section aria-label={tr("Run summary", "Übersicht der Analyse")} className="panel artifact-run-summary">
          <dl className="artifact-summary-metrics">
            <div><dt>{tr("Question", "Frage")}</dt><dd>{activeRun.question}</dd></div>
            <div><dt>{tr("Work file", "Arbeitsdatei")}</dt><dd>{activeLog?.original_filename ?? tr("Current work file", "Aktuelle Arbeitsdatei")}</dd></div>
            <div><dt>{tr("Analysis result", "Analyseergebnis")}</dt><dd>{outcome.label}</dd></div>
            <div>
              <dt>{activeRun.completed_at ? tr("Completed", "Abgeschlossen") : tr("Created", "Erstellt")}</dt>
              <dd>{finishedAt ? formatArtifactDate(finishedAt) : tr("Not available", "Nicht verfügbar")}</dd>
            </div>
            {activeRun.duration_ms != null && (
              <div><dt>{tr("Duration", "Dauer")}</dt><dd>{formatDuration(activeRun.duration_ms)}</dd></div>
            )}
            <div>
              <dt>{tr("Audit files", "Prüfdateien")}</dt>
              <dd>{summary.fileCount.toLocaleString(localeTag())} · {formatBytes(summary.totalSizeBytes)}</dd>
            </div>
          </dl>
        </section>
      )}
      <section aria-labelledby="generated-audit-files-title" className="panel">
        <h3 id="generated-audit-files-title">{tr("Generated audit files", "Erzeugte Prüfdateien")}</h3>
        {artifactsError ? (
          <ErrorMessage message={artifactsError} onRetry={retryArtifacts} />
        ) : artifactsStatus === "loading" ? (
          <p aria-label={tr("Loading run audit files", "Prüfdateien der Analyse werden geladen")} className="artifact-empty-state" role="status">
            <LoaderCircle aria-hidden="true" className="spin" size={18} />
            {tr("Loading run audit files…", "Prüfdateien der Analyse werden geladen…")}
          </p>
        ) : artifacts.length ? (
          <div className="artifact-group-list">
            {groups.map((group) => (
              <section className="artifact-group" key={group.group}>
                <header className="artifact-group-header">
                  <h4>{group.title}</h4>
                  <p>{group.description}</p>
                </header>
                <div className="artifact-file-list">
                  {group.artifacts.map(({ artifact, presentation }) => (
                    <article className="artifact-file-card" key={`${artifact.artifact_id}-${artifact.relative_path}`}>
                      <FileText aria-hidden="true" size={19} />
                      <div className="artifact-file-identity">
                        <h5>{presentation.title}</h5>
                        <span>{artifact.filename}</span>
                        <p>{presentation.description}</p>
                      </div>
                      <div className="artifact-file-meta">
                        <span>{presentation.typeLabel}</span>
                        <span>{formatBytes(artifact.size_bytes)}</span>
                        <span>{tr(`Created ${formatArtifactDate(artifact.created_at)}`, `Erstellt ${formatArtifactDate(artifact.created_at)}`)}</span>
                      </div>
                      <a
                        aria-label={tr(`Download ${artifact.filename}`, `${artifact.filename} herunterladen`)}
                        className="artifact-download-action"
                        download={artifact.filename}
                        href={artifactUrl(artifact.run_id, artifact.artifact_id)}
                      >
                        <Download aria-hidden="true" size={16} />
                        {tr("Download", "Herunterladen")}
                      </a>
                    </article>
                  ))}
                </div>
              </section>
            ))}
          </div>
        ) : (
          <p className="artifact-empty-state">
            {!activeRun
              ? tr("Ask Traceory a question to create run audit files.", "Stellen Sie Traceory eine Frage, um Prüfdateien für eine Analyse zu erzeugen.")
              : activeRun.lifecycle_status === "queued" || activeRun.lifecycle_status === "running"
                ? tr("Audit files will appear after the current analysis finishes.", "Die Prüfdateien erscheinen, sobald die aktuelle Analyse abgeschlossen ist.")
                : activeRun.lifecycle_status === "failed"
                  ? tr("The analysis ended before downloadable audit files were generated.", "Die Analyse wurde beendet, bevor herunterladbare Prüfdateien erzeugt wurden.")
                  : tr("This run did not generate downloadable audit files.", "Für diese Analyse wurden keine herunterladbaren Prüfdateien erzeugt.")}
          </p>
        )}
      </section>
    </div>
  );
}

function formatDuration(value: number): string {
  if (!Number.isFinite(value) || value < 0) return tr("Not available", "Nicht verfügbar");
  if (value < 1000) return `${Math.round(value).toLocaleString(localeTag())} ms`;
  return `${new Intl.NumberFormat(localeTag(), { maximumFractionDigits: 1 }).format(value / 1000)} ${tr("sec", "Sek.")}`;
}

function RightAgentPanel() {
  const {
    activeLog,
    activeRun,
    cases,
    caseFilterContext,
    approval,
    approvalStatus,
    approvalError,
    submitApprovalDecision,
    toolProposal,
    toolProposalStatus,
    toolProposalError,
    toolProposalNotice,
    submitToolProposalDecision,
    setScreen,
  } = useWorkbench();
  const outcome = presentRunOutcome(activeRun);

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
        <strong className="dataset-name" title={activeLog?.original_filename}>{activeLog?.original_filename ?? tr("No work file selected", "Keine Arbeitsdatei ausgewählt")}</strong>
        <div className="context-metrics">
          <div><span>{tr("Items in scope", "Vorgänge im Umfang")}</span><strong>{cases?.filtered_cases.toLocaleString(localeTag()) ?? "..."}</strong></div>
          <div><span>Events</span><strong>{activeLog?.row_count?.toLocaleString() ?? "..."}</strong></div>
        </div>
        <ActiveFilterSummary context={caseFilterContext} />
      </section>

      <DocumentPanel />

      {activeRun && (
        <section className="agent-side-section">
          <div className="agent-side-heading">
            <div>{outcome.tone === "progress" ? <LoaderCircle className="spin" size={17} /> : <OutcomeIcon outcome={outcome} />}<h3>{tr("Latest analysis", "Letzte Analyse")}</h3></div>
          </div>
          <p className="agent-side-copy">{outcome.label}</p>
          <button className="side-link-button" onClick={() => setScreen("artifacts")} type="button">
            <FolderOpen aria-hidden="true" size={16} /> {tr("Open run audit files", "Prüfdateien der Analyse öffnen")}
          </button>
        </section>
      )}

      {activeRun?.approval_id && (
        <ApprovalPanel
          approval={approval}
          compact
          error={approvalError || null}
          onDecision={submitApprovalDecision}
          status={approvalStatus}
        />
      )}

      {activeRun?.tool_proposal_id && (
        <ToolProposalPanel
          compact
          error={toolProposalError || null}
          notice={toolProposalNotice || null}
          onDecision={submitToolProposalDecision}
          proposal={toolProposal}
          status={toolProposalStatus}
        />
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

function RunOutcomeBadge({ run }: { run: RunOutcomeSnapshot }) {
  const outcome = presentRunOutcome(run);
  return (
    <span
      aria-label={outcome.label}
      className={`message-result-status ${outcome.tone}`}
      title={outcome.description || outcome.label}
    >
      <OutcomeIcon outcome={outcome} /> {outcome.label}
    </span>
  );
}

function OutcomeIcon({ outcome }: { outcome: ReturnType<typeof presentRunOutcome> }) {
  if (outcome.kind === "blocked") return <ShieldCheck size={14} />;
  if (outcome.tone === "success") return <CheckCircle2 size={14} />;
  if (outcome.tone === "warning" || outcome.tone === "danger") return <TriangleAlert size={14} />;
  return <LoaderCircle className={outcome.tone === "progress" ? "spin" : undefined} size={14} />;
}
