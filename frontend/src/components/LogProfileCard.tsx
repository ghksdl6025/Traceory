import type { LogProfileResponse } from "../types/api";

type Props = {
  profile: LogProfileResponse;
};

export default function LogProfileCard({ profile }: Props) {
  return (
    <section className="panel">
      <h2>Log overview</h2>
      <div className="metrics">
        <Metric label="Cases" value={profile.case_count} />
        <Metric label="Events" value={profile.event_count} />
        <Metric label="Activities" value={profile.activity_count} />
      </div>
      <p className="muted">
        {profile.time_range?.start ?? "unknown"} to {profile.time_range?.end ?? "unknown"}
      </p>
      {profile.validation_issues.length > 0 && (
        <div>
          <h3>Validation issues</h3>
          <ul>
            {profile.validation_issues.map((issue) => (
              <li key={`${issue.code}-${issue.column ?? ""}`}>
                <strong>{issue.severity}</strong>: {issue.message}
              </li>
            ))}
          </ul>
        </div>
      )}
      <List title="Top activities" rows={profile.top_activities.map((row) => `${row.name}: ${row.count}`)} />
      <List title="Top variants" rows={profile.top_variants.map((row) => `${row.variant}: ${row.count}`)} />
      <List
        title="Bottleneck candidates"
        rows={profile.simple_bottleneck_candidates.map(
          (row) => `${row.transition}: ${Math.round(row.average_waiting_seconds / 3600)}h avg`,
        )}
      />
    </section>
  );
}

function Metric({ label, value }: { label: string; value?: number | null }) {
  return (
    <div className="metric">
      <span>{label}</span>
      <strong>{value ?? "-"}</strong>
    </div>
  );
}

function List({ title, rows }: { title: string; rows: string[] }) {
  if (!rows.length) return null;
  return (
    <div>
      <h3>{title}</h3>
      <ul>{rows.slice(0, 5).map((row) => <li key={row}>{row}</li>)}</ul>
    </div>
  );
}
