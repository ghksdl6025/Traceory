import { useState } from "react";
import { useWorkbench } from "./WorkbenchProvider";
import { actions, artifacts, cases, columns, edges, logName, nodes, profile, validationIssues, variants, type ScreenId } from "./mockData";

const screens: Array<[ScreenId, string]> = [
  ["import", "Import"],
  ["map", "Map"],
  ["statistics", "Statistics"],
  ["cases", "Cases"],
  ["agent", "Agent"],
  ["actions", "Actions"],
  ["artifacts", "Artifacts"],
];

export function WorkbenchApp() {
  const { screen, setScreen, imported, phase } = useWorkbench();

  return (
    <div className="workbench-shell">
      <aside className="nav-rail">
        <div className="brand-mark">AP</div>
        {screens.map(([id, label]) => (
          <button
            className={screen === id ? "nav-item active" : "nav-item"}
            disabled={!imported && id !== "import"}
            key={id}
            onClick={() => setScreen(id)}
            type="button"
          >
            {label}
          </button>
        ))}
      </aside>

      <div className="workbench-main">
        <header className="workbench-header">
          <div>
            <h1>Agentic Process Analyst</h1>
            <p>{imported ? logName : "Mock workbench UI - API not connected"}</p>
          </div>
          <div className="status-row">
            <span className="pill">Local mock data</span>
            <span className={`pill ${phase}`}>Agent {phase}</span>
            <button className="ghost" onClick={() => setScreen("import")} type="button">Import log</button>
          </div>
        </header>

        <main className="workbench-content">
          {screen === "import" && <ImportScreen />}
          {screen === "map" && <MapScreen />}
          {screen === "statistics" && <StatisticsScreen />}
          {screen === "cases" && <CasesScreen />}
          {screen === "agent" && <AgentScreen />}
          {screen === "actions" && <ActionsScreen />}
          {screen === "artifacts" && <ArtifactsScreen />}
        </main>
      </div>
    </div>
  );
}

function ImportScreen() {
  const { importLog } = useWorkbench();
  const [uploaded, setUploaded] = useState(false);

  return (
    <section className="import-screen">
      <div className="hero-copy">
        <h2>Upload a CSV event log</h2>
        <p>The current UI uses mock data only. API wiring will be added later.</p>
      </div>
      {!uploaded ? (
        <button className="drop-target" onClick={() => setUploaded(true)} type="button">
          <strong>Drop CSV here or click to browse</strong>
          <span>Mock file selected: {logName}</span>
        </button>
      ) : (
        <div className="panel-stack">
          <section className="panel">
            <h3>{logName}</h3>
            <p>{profile.caseCount.toLocaleString()} cases / {profile.eventCount.toLocaleString()} events / {profile.activityCount} activities</p>
          </section>
          <Table title="Detected columns" columns={["Role", "Column", "Sample"]} rows={columns} />
          <section className="panel">
            <h3>Validation</h3>
            <ul>{validationIssues.map((issue) => <li key={issue.message}>{issue.severity}: {issue.message}</li>)}</ul>
          </section>
          <button onClick={importLog} type="button">Analyze with agent</button>
        </div>
      )}
    </section>
  );
}

function MapScreen() {
  return (
    <div className="analysis-layout">
      <aside className="left-panel">
        <h2>Profile</h2>
        <Metric label="Cases" value={profile.caseCount.toLocaleString()} />
        <Metric label="Events" value={profile.eventCount.toLocaleString()} />
        <Metric label="Activities" value={String(profile.activityCount)} />
        <h3>Filters</h3>
        <p className="muted">Activity, timeframe, and variant filters are placeholders.</p>
      </aside>
      <section className="center-panel">
        <div className="toolbar">
          <button type="button">Frequency</button>
          <button className="ghost" type="button">Performance</button>
          <button className="ghost" type="button">Activities</button>
          <button className="ghost" type="button">Paths</button>
        </div>
        <div className="map-canvas">
          {nodes.map((node) => (
            <div
              className={node.bottleneck ? "map-node bottleneck" : "map-node"}
              key={node.id}
              style={{ left: `${node.x}%`, top: `${node.y}%` }}
            >
              <strong>{node.label}</strong>
              <span>{node.count.toLocaleString()} events</span>
            </div>
          ))}
        </div>
        <Table title="Transition edges" columns={["From", "To", "Count", "Waiting"]} rows={edges} />
      </section>
      <RightAgentPanel />
    </div>
  );
}

function StatisticsScreen() {
  return (
    <div className="screen-grid">
      <section className="panel metric-grid">
        <Metric label="Cases" value={profile.caseCount.toLocaleString()} />
        <Metric label="Events" value={profile.eventCount.toLocaleString()} />
        <Metric label="Activities" value={String(profile.activityCount)} />
        <Metric label="Time range" value={profile.timeRange} />
        <Metric label="Avg duration" value={`${profile.avgDurationDays}d`} />
        <Metric label="Median duration" value={`${profile.medianDurationDays}d`} />
      </section>
      <Table title="Top variants" columns={["Variant", "Cases", "Share", "Median"]} rows={variants} />
      <Table title="Bottleneck candidates" columns={["From", "To", "Count", "Waiting"]} rows={edges.slice(3)} />
    </div>
  );
}

function CasesScreen() {
  return (
    <div className="screen-grid">
      <Table title="Cases" columns={["Case", "Variant", "Events", "Duration", "Status"]} rows={cases} />
      <section className="panel">
        <h3>Case drill-down</h3>
        <p className="muted">Detailed event timelines are mock-only in this imported UI. Backend case drill-down is not connected yet.</p>
      </section>
    </div>
  );
}

function AgentScreen() {
  const { phase, question, answer, runId } = useWorkbench();
  return (
    <div className="analysis-layout">
      <section className="center-panel">
        <AgentQuestionBox />
        <section className="panel">
          <h2>Agent result</h2>
          <p className={`pill ${phase}`}>Status: {phase}</p>
          {runId && <p className="muted">Run: {runId}</p>}
          {question && <p><strong>Question:</strong> {question}</p>}
          {answer ? <p>{answer}</p> : <p className="muted">Ask a question to generate a mock analysis report.</p>}
        </section>
      </section>
      <RightAgentPanel />
    </div>
  );
}

function ActionsScreen() {
  const { actions: actionState, setActionStatus } = useWorkbench();
  return (
    <div className="screen-grid">
      <section className="panel">
        <h2>Action proposals</h2>
        <p className="muted">Placeholder decision workflow. No API call and no real business action execution.</p>
      </section>
      {actionState.map((action) => (
        <section className="panel action-card" key={action.id}>
          <h3>{action.title}</h3>
          <p>Status: {action.status}</p>
          <div className="button-row">
            <button onClick={() => setActionStatus(action.id, "approved")} type="button">Approve simulation</button>
            <button className="ghost" onClick={() => setActionStatus(action.id, "rejected")} type="button">Reject</button>
            <button className="ghost" onClick={() => setActionStatus(action.id, "skipped")} type="button">Skip</button>
          </div>
        </section>
      ))}
    </div>
  );
}

function ArtifactsScreen() {
  return (
    <div className="screen-grid">
      <section className="panel">
        <h2>Artifacts</h2>
        <p className="muted">Placeholder artifact browser. Downloads are not wired to the backend in this mock UI pass.</p>
      </section>
      <Table title="Mock artifacts" columns={["File", "Description", "Size"]} rows={artifacts} />
    </div>
  );
}

function RightAgentPanel() {
  return (
    <aside className="right-panel">
      <AgentQuestionBox />
      <section className="panel">
        <h3>Safety boundary</h3>
        <p className="muted">Approved actions are simulation-only. No emails, ERP writes, database updates, or production RPA triggers.</p>
      </section>
    </aside>
  );
}

function AgentQuestionBox() {
  const { askAgent, phase } = useWorkbench();
  const [text, setText] = useState("What are the main bottlenecks?");
  const prompts = [
    "What are the main bottlenecks?",
    "Where does rework appear?",
    "Which steps should we improve first?",
    "What could be safely automated?",
  ];

  return (
    <section className="panel">
      <h2>Agent</h2>
      <textarea value={text} onChange={(event) => setText(event.target.value)} />
      <div className="prompt-list">
        {prompts.map((prompt) => (
          <button className="ghost" key={prompt} onClick={() => setText(prompt)} type="button">{prompt}</button>
        ))}
      </div>
      <button disabled={phase === "queued" || phase === "running"} onClick={() => askAgent(text)} type="button">
        {phase === "queued" || phase === "running" ? "Running..." : "Ask agent"}
      </button>
    </section>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return <div className="metric"><span>{label}</span><strong>{value}</strong></div>;
}

function Table({ title, columns, rows }: { title: string; columns: string[]; rows: string[][] }) {
  return (
    <section className="panel table-panel">
      <h3>{title}</h3>
      <table>
        <thead><tr>{columns.map((column) => <th key={column}>{column}</th>)}</tr></thead>
        <tbody>{rows.map((row, index) => <tr key={index}>{row.map((cell) => <td key={cell}>{cell}</td>)}</tr>)}</tbody>
      </table>
    </section>
  );
}
