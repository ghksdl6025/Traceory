import type { RunResultResponse } from "../types/api";
import RunStatusBadge from "./RunStatusBadge";

type Props = {
  run: RunResultResponse;
};

export default function AnswerCard({ run }: Props) {
  return (
    <section className="panel">
      <div className="split">
        <h2>Agent answer</h2>
        <RunStatusBadge lifecycleStatus={run.lifecycle_status} runtimeStatus={run.runtime_status} />
      </div>
      {run.error ? <div className="error">{run.error.message}</div> : <p>{run.answer ?? "Waiting for answer..."}</p>}
    </section>
  );
}
