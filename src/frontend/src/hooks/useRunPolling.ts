import { useEffect, useState } from "react";
import { getRun } from "../api/runs";
import { ApiError } from "../api/client";
import { isTerminalRun } from "../adapters/runAdapter";
import type { RunResultResponse } from "../types/api";

export function useRunPolling(runId: string | null) {
  const [run, setRun] = useState<RunResultResponse | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!runId) {
      setRun(null);
      setError("");
      return;
    }

    let cancelled = false;
    let timer: number | undefined;
    let pollCount = 0;

    async function poll() {
      try {
        const next = await getRun(runId as string);
        if (cancelled) return;
        setRun(next);
        setError("");
        if (!isTerminalRun(next)) {
          pollCount += 1;
          timer = window.setTimeout(poll, pollCount <= 8 ? 250 : 1500);
        }
      } catch (err) {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Could not poll run status.");
        if (err instanceof ApiError && err.status === 404) return;
        timer = window.setTimeout(poll, 3000);
      }
    }

    void poll();

    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [runId]);

  return { run, error };
}
