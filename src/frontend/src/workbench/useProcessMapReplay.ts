import { useCallback, useEffect, useRef, useState } from "react";
import { getProcessReplay } from "../api/logs";
import { tr } from "../locale";
import { REPLAY_FRAME_DURATION_MS } from "../features/process-replay/ProcessReplayControls";
import type { CaseFilterContext, ProcessReplayResponse } from "../types/api";

type ReplayStatus = "idle" | "loading" | "loaded" | "error";

type ProcessMapReplay = {
  replay: ProcessReplayResponse | null;
  status: ReplayStatus;
  error: string;
  frameIndex: number;
  playing: boolean;
  speed: number;
  retry: () => Promise<void>;
  setFrameIndex: (index: number) => void;
  setPlaying: (playing: boolean) => void;
  setSpeed: (speed: number) => void;
  stop: () => void;
};

export function useProcessMapReplay(
  logId: string | null,
  filterContext: CaseFilterContext,
  scopeKey: string,
  enabled: boolean,
): ProcessMapReplay {
  const [replay, setReplay] = useState<ProcessReplayResponse | null>(null);
  const [status, setStatus] = useState<ReplayStatus>("idle");
  const [error, setError] = useState("");
  const [frameIndex, setFrameIndexState] = useState(0);
  const [playing, setPlayingState] = useState(false);
  const [speed, setSpeed] = useState(1);
  const requestRef = useRef(0);
  const filterContextRef = useRef(filterContext);
  filterContextRef.current = filterContext;

  const load = useCallback(async () => {
    if (!logId) return;
    const requestId = requestRef.current + 1;
    requestRef.current = requestId;
    setStatus("loading");
    setError("");
    try {
      const result = await getProcessReplay(logId, filterContextRef.current);
      if (requestRef.current !== requestId) return;
      setReplay(result);
      setFrameIndexState(0);
      setStatus("loaded");
    } catch (loadError) {
      if (requestRef.current !== requestId) return;
      setReplay(null);
      setStatus("error");
      setError(loadError instanceof Error
        ? loadError.message
        : tr("Replay could not be prepared.", "Wiedergabe konnte nicht vorbereitet werden."));
    }
  }, [logId]);

  useEffect(() => {
    requestRef.current += 1;
    setPlayingState(false);
    setFrameIndexState(0);
    setReplay(null);
    setError("");
    setStatus("idle");
    if (enabled && logId) void load();
  }, [enabled, load, logId, scopeKey]);

  useEffect(() => {
    if (!playing || !replay?.frames.length) return;
    const frameDuration = REPLAY_FRAME_DURATION_MS / speed;
    let previousTime = performance.now();
    let elapsed = 0;
    let animationFrame = 0;
    const tick = (now: number) => {
      elapsed += Math.min(now - previousTime, frameDuration);
      previousTime = now;
      if (elapsed >= frameDuration) {
        const steps = Math.floor(elapsed / frameDuration);
        elapsed -= steps * frameDuration;
        setFrameIndexState((current) => {
          const next = Math.min(replay.frames.length - 1, current + steps);
          if (next >= replay.frames.length - 1) setPlayingState(false);
          return next;
        });
      }
      animationFrame = window.requestAnimationFrame(tick);
    };
    animationFrame = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(animationFrame);
  }, [playing, replay?.frames.length, speed]);

  function setPlaying(next: boolean) {
    if (next && replay?.frames.length && frameIndex >= replay.frames.length - 1) {
      setFrameIndexState(0);
    }
    setPlayingState(next);
  }

  function setFrameIndex(index: number) {
    setPlayingState(false);
    setFrameIndexState(index);
  }

  return {
    replay,
    status,
    error,
    frameIndex,
    playing,
    speed,
    retry: load,
    setFrameIndex,
    setPlaying,
    setSpeed,
    stop: () => setPlayingState(false),
  };
}
