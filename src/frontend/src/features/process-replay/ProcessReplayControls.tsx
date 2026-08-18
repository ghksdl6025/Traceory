import { Clock3, Pause, Play, SkipBack, SkipForward } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { formatSeconds } from "../../adapters/profileAdapter";
import { localeTag, tr } from "../../locale";
import type { ProcessReplayResponse } from "../../types/api";

export const REPLAY_FRAME_DURATION_MS = 300;

type ProcessReplayControlsProps = {
  replay: ProcessReplayResponse | null;
  loading: boolean;
  error: string;
  frameIndex: number;
  playing: boolean;
  speed: number;
  onFrameChange: (index: number) => void;
  onPlayingChange: (playing: boolean) => void;
  onSpeedChange: (speed: number) => void;
  onRetry: () => void;
  visibleMovingCount: number;
  visibleWaitingCount: number;
  visibleRouteCoverage: number | null;
};

export function ProcessReplayControls({
  replay,
  loading,
  error,
  frameIndex,
  playing,
  speed,
  onFrameChange,
  onPlayingChange,
  onSpeedChange,
  onRetry,
  visibleMovingCount,
  visibleWaitingCount,
  visibleRouteCoverage,
}: ProcessReplayControlsProps) {
  const frameCount = replay?.frames.length ?? 0;
  const safeIndex = frameCount ? Math.min(Math.max(frameIndex, 0), frameCount - 1) : 0;
  const visualFrameRef = useRef(safeIndex);
  const [visualFrameIndex, setVisualFrameIndex] = useState(safeIndex);
  const pressureChart = useMemo(() => {
    const frames = replay?.frames ?? [];
    const maximum = Math.max(...frames.flatMap((frame) => [frame.waiting_count, frame.moving_count]), 1);
    return {
      moving: chartPoints(frames.map((frame) => frame.moving_count), maximum),
      waiting: chartPoints(frames.map((frame) => frame.waiting_count), maximum),
    };
  }, [replay]);

  useEffect(() => {
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!playing || reducedMotion || safeIndex >= frameCount - 1) {
      if (Math.floor(visualFrameRef.current) !== safeIndex || reducedMotion || safeIndex >= frameCount - 1) {
        visualFrameRef.current = safeIndex;
        setVisualFrameIndex(safeIndex);
      }
      return;
    }

    const frameDuration = REPLAY_FRAME_DURATION_MS / speed;
    const startPosition = Math.min(safeIndex + 1, Math.max(safeIndex, visualFrameRef.current));
    const startedAt = performance.now();
    const remainingDuration = Math.max(1, (safeIndex + 1 - startPosition) * frameDuration);
    let animationFrame = 0;
    const tick = (now: number) => {
      const progress = Math.min(1, (now - startedAt) / remainingDuration);
      const nextPosition = startPosition + (safeIndex + 1 - startPosition) * progress;
      visualFrameRef.current = nextPosition;
      setVisualFrameIndex(nextPosition);
      if (progress < 1) animationFrame = window.requestAnimationFrame(tick);
    };
    animationFrame = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(animationFrame);
  }, [frameCount, playing, safeIndex, speed]);

  if (loading) {
    return (
      <div className="process-replay-state" role="status">
        <span className="process-replay-state-mark" aria-hidden="true" />
        <div><strong>{tr("Preparing scope replay", "Wiedergabe des Umfangs wird vorbereitet")}</strong><span>{tr("Reading all timestamped items in the current scope.", "Alle Vorgänge mit Zeitstempel im aktuellen Umfang werden gelesen.")}</span></div>
      </div>
    );
  }
  if (error) {
    return (
      <div className="process-replay-state is-error" role="alert">
        <div><strong>{tr("Replay could not be prepared", "Wiedergabe konnte nicht vorbereitet werden")}</strong><span>{error}</span></div>
        <button onClick={onRetry} type="button">{tr("Try again", "Erneut versuchen")}</button>
      </div>
    );
  }
  if (!replay?.frames.length) {
    return (
      <div className="process-replay-state">
        <Clock3 aria-hidden="true" />
        <div>
          <strong>{tr("Timestamps are needed for replay", "Für die Wiedergabe werden Zeitstempel benötigt")}</strong>
          <span>{tr("The process map remains available, but this scope has no replayable event times.", "Die Prozesskarte bleibt verfügbar, aber dieser Umfang enthält keine abspielbaren Ereigniszeiten.")}</span>
        </div>
      </div>
    );
  }

  const frames = replay.frames;
  const current = frames[safeIndex];
  const cursorX = frames.length <= 1 ? 0 : visualFrameIndex / (frames.length - 1) * 1000;
  const status = playing
    ? tr("Replay playing", "Wiedergabe läuft")
    : safeIndex === frames.length - 1
      ? tr("Replay finished", "Wiedergabe beendet")
      : tr("Replay paused", "Wiedergabe pausiert");

  return (
    <div className="process-replay-controls">
      <div className="process-replay-transport">
        <button
          aria-label={playing ? tr("Pause replay", "Wiedergabe pausieren") : tr("Play current scope", "Aktuellen Umfang abspielen")}
          className="process-replay-play"
          onClick={() => onPlayingChange(!playing)}
          type="button"
        >
          {playing ? <Pause aria-hidden="true" /> : <Play aria-hidden="true" />}
        </button>
        <button aria-label={tr("Previous time step", "Vorheriger Zeitschritt")} disabled={safeIndex === 0} onClick={() => onFrameChange(safeIndex - 1)} type="button"><SkipBack aria-hidden="true" /></button>
        <button aria-label={tr("Next time step", "Nächster Zeitschritt")} disabled={safeIndex === frames.length - 1} onClick={() => onFrameChange(safeIndex + 1)} type="button"><SkipForward aria-hidden="true" /></button>
        <label className="process-replay-speed">
          <span className="sr-only">{tr("Replay speed", "Wiedergabegeschwindigkeit")}</span>
          <select autoComplete="off" name="replay-speed" value={speed} onChange={(event) => onSpeedChange(Number(event.target.value))}>
            {[0.5, 1, 2, 4].map((value) => <option key={value} value={value}>{value}×</option>)}
          </select>
        </label>
      </div>

      <div className="process-replay-timeline">
        <div className="process-replay-timeline-head">
          <strong>{tr(`Window from ${formatReplayTimestamp(current.timestamp)}`, `Fenster ab ${formatReplayTimestamp(current.timestamp)}`)}</strong>
          <span className="process-replay-compact-readout">
            <b className="is-moving">{current.moving_count.toLocaleString(localeTag())} {tr("moved", "bewegt")}</b>
            <b className="is-waiting">{current.waiting_count.toLocaleString(localeTag())} {tr("waiting", "wartend")}</b>
            <b>{current.completed_case_total.toLocaleString(localeTag())} {tr("complete", "abgeschlossen")}</b>
          </span>
          <span>{tr(
            `${replay.replayable_case_count.toLocaleString(localeTag())} items · totals for each ${formatBucket(replay.bucket_seconds)} window`,
            `${replay.replayable_case_count.toLocaleString(localeTag())} Vorgänge · Summen je ${formatBucket(replay.bucket_seconds)}-Fenster`,
          )}</span>
        </div>
        <div className="process-replay-pressure">
          <svg aria-hidden="true" preserveAspectRatio="none" viewBox="0 0 1000 48">
            <path className="process-replay-wait-area" d={areaPath(pressureChart.waiting)} />
            <polyline className="process-replay-wait-line" points={pressureChart.waiting} />
            <polyline className="process-replay-move-line" points={pressureChart.moving} />
            <line className="process-replay-cursor" x1={cursorX} x2={cursorX} y1="1" y2="47" />
          </svg>
          <input
            aria-label={tr("Replay timeline", "Wiedergabe-Zeitleiste")}
            aria-valuetext={tr(
              `Window from ${formatReplayTimestamp(current.timestamp)}. ${current.moving_count} moved, ${current.waiting_count} waiting.`,
              `Fenster ab ${formatReplayTimestamp(current.timestamp)}. ${current.moving_count} bewegt, ${current.waiting_count} wartend.`,
            )}
            max={frames.length - 1}
            min={0}
            onChange={(event) => onFrameChange(Number(event.target.value))}
            step={1}
            type="range"
            value={safeIndex}
          />
        </div>
        <div className="process-replay-axis" aria-hidden="true"><span>{formatReplayTimestamp(replay.start_timestamp)}</span><span>{formatReplayTimestamp(replay.end_timestamp)}</span></div>
      </div>

      <div className="process-replay-readout" aria-label={tr("All filtered items in the current time window", "Alle gefilterten Vorgänge im aktuellen Zeitfenster")}>
        <small className="process-replay-scope-label">{tr("All filtered items", "Alle gefilterten Vorgänge")}</small>
        <span className="is-moving"><i aria-hidden="true" /><b>{current.moving_count.toLocaleString(localeTag())}</b>{tr("moved", "bewegt")}</span>
        <span className="is-waiting"><i aria-hidden="true" /><b>{current.waiting_count.toLocaleString(localeTag())}</b>{tr("waiting", "wartend")}</span>
        <span className="is-complete"><i aria-hidden="true" /><b>{current.completed_case_total.toLocaleString(localeTag())}</b>{tr("complete", "abgeschlossen")}</span>
        <small className="process-replay-map-coverage">{tr(
          `On map: ${visibleMovingCount.toLocaleString(localeTag())}/${current.moving_count.toLocaleString(localeTag())} moved · ${visibleWaitingCount.toLocaleString(localeTag())}/${current.waiting_count.toLocaleString(localeTag())} waiting${visibleRouteCoverage == null ? "" : ` · ${visibleRouteCoverage.toFixed(1)}% of routes shown`}`,
          `Auf Karte: ${visibleMovingCount.toLocaleString(localeTag())}/${current.moving_count.toLocaleString(localeTag())} bewegt · ${visibleWaitingCount.toLocaleString(localeTag())}/${current.waiting_count.toLocaleString(localeTag())} wartend${visibleRouteCoverage == null ? "" : ` · ${visibleRouteCoverage.toFixed(1)}% der Routen angezeigt`}`,
        )}</small>
        {replay.unplaced_event_count > 0 && <small>{tr(
          `${replay.unplaced_event_count.toLocaleString(localeTag())} events without a valid time are not placed`,
          `${replay.unplaced_event_count.toLocaleString(localeTag())} Ereignisse ohne gültige Zeit sind nicht platziert`,
        )}</small>}
      </div>
      <span className="sr-only" aria-live="polite">{status}</span>
    </div>
  );
}

function chartPoints(values: number[], max: number): string {
  if (!values.length) return "";
  return values.map((value, index) => {
    const x = values.length === 1 ? 0 : index / (values.length - 1) * 1000;
    const y = 45 - value / max * 38;
    return `${x.toFixed(2)},${y.toFixed(2)}`;
  }).join(" ");
}

function areaPath(points: string): string {
  if (!points) return "";
  return `M0,48 L${points.replaceAll(" ", " L")} L1000,48 Z`;
}

function formatReplayTimestamp(value: string | null): string {
  if (!value) return tr("Time unavailable", "Zeit nicht verfügbar");
  return new Intl.DateTimeFormat(localeTag(), {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function formatBucket(value: number | null): string {
  if (value == null) return tr("unknown", "unbekannt");
  if (value < 60) return tr(`${Math.max(value, .1).toFixed(value < 1 ? 1 : 0)}s`, `${Math.max(value, .1).toFixed(value < 1 ? 1 : 0)} Sek.`);
  if (value < 3600) return tr(`${(value / 60).toFixed(1)}m`, `${(value / 60).toFixed(1)} Min.`);
  return formatSeconds(value);
}
