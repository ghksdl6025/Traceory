import RunStatusBadge from "../components/RunStatusBadge";
import type { RunResultResponse } from "../types/api";

type Props = {
  run: RunResultResponse | null;
};

export default function AgentRunPage({ run }: Props) {
  return (
    <section className="panel">
      <h2>Run in progress</h2>
      <RunStatusBadge lifecycleStatus={run?.lifecycle_status ?? "queued"} runtimeStatus={run?.runtime_status} />
      <p className="muted">Polling the backend for the latest result.</p>
    </section>
  );
}
