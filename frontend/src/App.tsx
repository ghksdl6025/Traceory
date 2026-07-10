import { useEffect, useState } from "react";
import { API_BASE_URL } from "./api/client";
import { getLogPreview, getLogProfile, getProcessMap } from "./api/logs";
import { submitRuntimeQuery } from "./api/runtime";
import { getRun, getRunArtifacts } from "./api/runs";
import AgentQuestionBox from "./components/AgentQuestionBox";
import AnswerCard from "./components/AnswerCard";
import ApprovalCard from "./components/ApprovalCard";
import ArtifactList from "./components/ArtifactList";
import ErrorMessage from "./components/ErrorMessage";
import RunStatusBadge from "./components/RunStatusBadge";
import ToolProposalCard from "./components/ToolProposalCard";
import UploadPage from "./pages/UploadPage";
import type {
  LogPreviewResponse,
  LogProfileResponse,
  LogUploadResponse,
  ProcessMapResponse,
  RunArtifact,
  RunResultResponse,
} from "./types/api";

const STORAGE_KEY = "process-agent-log-id";
type Tab = "Map" | "Statistics" | "Cases" | "Agent";

export default function App() {
  const [logId, setLogId] = useState(() => localStorage.getItem(STORAGE_KEY) ?? "");
  const [profile, setProfile] = useState<LogProfileResponse | null>(null);
  const [preview, setPreview] = useState<LogPreviewResponse | null>(null);
  const [processMap, setProcessMap] = useState<ProcessMapResponse | null>(null);
  const [run, setRun] = useState<RunResultResponse | null>(null);
  const [artifacts, setArtifacts] = useState<RunArtifact[]>([]);
  const [activeTab, setActiveTab] = useState<Tab>("Map");
  const [busy, setBusy] = useState(false);
  const [health, setHealth] = useState<"online" | "offline" | "checking">("checking");
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    fetch(`${API_BASE_URL}/health`).then(() => setHealth("online")).catch(() => setHealth("offline"));
  }, []);

  useEffect(() => {
    if (!logId) return;
    setError(null);
    Promise.all([getLogProfile(logId), getLogPreview(logId), getProcessMap(logId)])
      .then(([nextProfile, nextPreview, nextProcessMap]) => {
        setProfile(nextProfile);
        setPreview(nextPreview);
        setProcessMap(nextProcessMap);
      })
      .catch(setError);
  }, [logId]);

  useEffect(() => {
    if (!run || !["queued", "running"].includes(run.lifecycle_status)) return;
    const timer = window.setInterval(async () => {
      try {
        const next = await getRun(run.run_id);
        setRun(next);
        if (["completed", "failed"].includes(next.lifecycle_status)) {
          window.clearInterval(timer);
          setArtifacts((await getRunArtifacts(next.run_id)).artifacts);
        }
      } catch (exc) {
        setError(exc);
        window.clearInterval(timer);
      }
    }, 1800);
    return () => window.clearInterval(timer);
  }, [run]);

  function onUploaded(log: LogUploadResponse) {
    localStorage.setItem(STORAGE_KEY, log.log_id);
    setLogId(log.log_id);
    setProfile(null);
    setPreview(null);
    setProcessMap(null);
    setRun(null);
    setArtifacts([]);
  }

  async function ask(question: string) {
    setBusy(true);
    setError(null);
    setActiveTab("Agent");
    try {
      const response = await submitRuntimeQuery(logId, question);
      setRun(response);
      setArtifacts(response.artifacts ?? []);
    } catch (exc) {
      setError(exc);
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    localStorage.removeItem(STORAGE_KEY);
    setLogId("");
    setProfile(null);
    setPreview(null);
    setProcessMap(null);
    setRun(null);
    setArtifacts([]);
    setError(null);
  }

  return (
    <div className="app-shell">
      <header className="app-header">
        <div>
          <h1>Agentic Process Analyst</h1>
          <p>{profile ? `Log ${profile.log_id.slice(0, 8)} - ${profile.event_count} events` : "Process mining workbench"}</p>
        </div>
        <div className="header-actions">
          <span className={`health ${health}`}>Backend {health}</span>
          {run && <RunStatusBadge lifecycleStatus={run.lifecycle_status} runtimeStatus={run.runtime_status} />}
          {logId && <button className="secondary" onClick={reset}>Import new log</button>}
        </div>
      </header>

      <ErrorMessage error={error} />

      {!logId && <UploadPage onUploaded={onUploaded} />}
      {logId && !profile && <section className="import-card"><p className="muted">Loading log profile...</p></section>}
      {logId && profile && (
        <div className="workbench">
          <aside className="sidebar left-sidebar">
            <ProfilePanel profile={profile} />
          </aside>
          <section className="workspace">
            <nav className="tabs">
              {(["Map", "Statistics", "Cases", "Agent"] as Tab[]).map((tab) => (
                <button className={activeTab === tab ? "tab active" : "tab"} key={tab} onClick={() => setActiveTab(tab)}>
                  {tab}
                </button>
              ))}
            </nav>
            <div className="workspace-body">
              {activeTab === "Map" && <MapTab processMap={processMap} />}
              {activeTab === "Statistics" && <StatisticsTab profile={profile} />}
              {activeTab === "Cases" && <CasesTab preview={preview} />}
              {activeTab === "Agent" && <AgentTab run={run} artifacts={artifacts} onAsk={ask} busy={busy} />}
            </div>
          </section>
          <aside className="sidebar right-sidebar">
            <AgentQuestionBox onSubmit={ask} busy={busy} compact />
            <LatestRun run={run} />
            {run?.approval_id && <ApprovalCard approvalId={run.approval_id} />}
            {run?.tool_proposal_id && <ToolProposalCard proposalId={run.tool_proposal_id} />}
          </aside>
        </div>
      )}
    </div>
  );
}

function ProfilePanel({ profile }: { profile: LogProfileResponse }) {
  return (
    <>
      <h2>Log profile</h2>
      <div className="side-metrics">
        <Metric label="Cases" value={profile.case_count} />
        <Metric label="Events" value={profile.event_count} />
        <Metric label="Activities" value={profile.activity_count} />
      </div>
      <h3>Validation</h3>
      {profile.validation_issues.length ? (
        <ul className="compact-list">
          {profile.validation_issues.map((issue) => (
            <li key={`${issue.code}-${issue.column ?? ""}`}><strong>{issue.severity}</strong> {issue.message}</li>
          ))}
        </ul>
      ) : (
        <p className="muted">No validation issues detected.</p>
      )}
      <h3>Filters</h3>
      <p className="muted">Activity, timeframe, and variant filters will be added in a later phase.</p>
    </>
  );
}

function MapTab({ processMap }: { processMap: ProcessMapResponse | null }) {
  return (
    <div>
      <div className="map-toolbar">
        <div className="segmented"><button>Frequency</button><button className="secondary">Performance</button></div>
        <div className="segmented"><button>Activities</button><button className="secondary">Paths</button></div>
      </div>
      {!processMap && <p className="muted">Loading process map...</p>}
      {processMap?.warnings.length ? <p className="muted">Warnings: {processMap.warnings.join(", ")}</p> : null}
      <div className="process-canvas">
        {processMap?.nodes.length ? processMap.nodes.slice(0, 10).map((node, index) => (
          <div className="process-node-wrap" key={node.id}>
            <div className="process-node">
              <span>{node.label}</span>
              <small>{node.count} events / {node.case_count} cases</small>
            </div>
            {index < Math.min(processMap.nodes.length, 10) - 1 && <div className="edge">&gt;</div>}
          </div>
        )) : <p className="muted">No process map data available.</p>}
      </div>
      {processMap && (
        <DataList
          title="Transition edges"
          rows={processMap.edges.map((edge) => [
            `${edge.source} -> ${edge.target}`,
            edge.avg_waiting_seconds == null
              ? `${edge.count}x`
              : `${edge.count}x / ${Math.round(edge.avg_waiting_seconds / 3600)}h avg`,
          ])}
        />
      )}
    </div>
  );
}

function StatisticsTab({ profile }: { profile: LogProfileResponse }) {
  return (
    <div>
      <div className="metrics">
        <Metric label="Cases" value={profile.case_count} />
        <Metric label="Events" value={profile.event_count} />
        <Metric label="Activities" value={profile.activity_count} />
        <Metric label="Avg duration" value={hours(profile.average_case_duration_seconds)} suffix="h" />
        <Metric label="Median duration" value={hours(profile.median_case_duration_seconds)} suffix="h" />
      </div>
      <p className="muted">{profile.time_range.start ?? "unknown"} to {profile.time_range.end ?? "unknown"}</p>
      <DataList title="Top activities" rows={profile.top_activities.map((item) => [item.name, item.count])} />
      <DataList title="Top variants" rows={profile.top_variants.map((item) => [item.variant, item.count])} />
      <DataList title="Bottleneck candidates" rows={profile.simple_bottleneck_candidates.map((item) => [item.transition, `${Math.round(item.average_waiting_seconds / 3600)}h avg`])} />
    </div>
  );
}

function CasesTab({ preview }: { preview: LogPreviewResponse | null }) {
  if (!preview) return <p className="muted">Loading preview rows...</p>;
  return (
    <div>
      <p className="muted">Showing {preview.rows.length} of {preview.row_count} rows. Detailed case drill-down will be added in a later backend phase.</p>
      <div className="table-scroll">
        <table>
          <thead><tr>{preview.columns.map((column) => <th key={column}>{column}</th>)}</tr></thead>
          <tbody>
            {preview.rows.map((row, index) => (
              <tr key={index}>{preview.columns.map((column) => <td key={column}>{String(row[column] ?? "")}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function AgentTab({ run, artifacts, onAsk, busy }: {
  run: RunResultResponse | null;
  artifacts: RunArtifact[];
  onAsk: (question: string) => void;
  busy: boolean;
}) {
  return (
    <div>
      <AgentQuestionBox onSubmit={onAsk} busy={busy} />
      {run ? <AnswerCard run={run} /> : <p className="muted">Ask a question to start a background runtime run.</p>}
      {run && <ArtifactList runId={run.run_id} artifacts={artifacts} />}
    </div>
  );
}

function LatestRun({ run }: { run: RunResultResponse | null }) {
  return (
    <section className="mini-panel">
      <h2>Latest run</h2>
      {run ? (
        <>
          <RunStatusBadge lifecycleStatus={run.lifecycle_status} runtimeStatus={run.runtime_status} />
          <p className="muted">{run.question}</p>
          {run.answer && <p>{run.answer}</p>}
          {run.error && <div className="error">{run.error.message}</div>}
        </>
      ) : <p className="muted">No run yet.</p>}
    </section>
  );
}

function Metric({ label, value, suffix = "" }: { label: string; value?: number | null; suffix?: string }) {
  return <div className="metric"><span>{label}</span><strong>{value ?? "-"}{value != null ? suffix : ""}</strong></div>;
}

function DataList({ title, rows }: { title: string; rows: Array<[string, string | number]> }) {
  if (!rows.length) return null;
  return (
    <section className="stat-block">
      <h3>{title}</h3>
      <table><tbody>{rows.slice(0, 8).map(([name, value]) => <tr key={name}><td>{name}</td><td>{value}</td></tr>)}</tbody></table>
    </section>
  );
}

function hours(seconds?: number | null): number | null {
  return seconds == null ? null : Math.round(seconds / 3600);
}
