import {
  BaseEdge,
  EdgeLabelRenderer,
  getSmoothStepPath,
  Handle,
  Position,
  useStore,
  type EdgeProps,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useLayoutEffect, useRef, useState, type CSSProperties } from "react";
import {
  type WorkbenchFlowNode,
  type WorkbenchMapEdgeData,
} from "../../adapters/processMapAdapter";
import { localeTag, tr } from "../../locale";

export const nodeTypes = {
  processActivity: ProcessActivityNode,
  processTerminal: ProcessTerminalNode,
};

export const edgeTypes = {
  processEdge: ProcessEdge,
};

const REPLAY_TOKEN_SLOTS = 6;

/** Keeps floating map details legible while React Flow zooms the graph beneath them. */
export function ProcessMapViewportBridge() {
  const markerRef = useRef<HTMLSpanElement>(null);
  const zoom = useStore((state) => state.transform[2]);

  useLayoutEffect(() => {
    const mapRoot = markerRef.current?.closest<HTMLElement>(".react-flow");
    const inverseZoom = 1 / Math.max(zoom, 0.01);
    mapRoot?.style.setProperty("--process-map-inverse-zoom", String(inverseZoom));
    mapRoot?.style.setProperty("--process-map-label-scale", String(Math.min(1.6, Math.max(1, inverseZoom))));
  }, [zoom]);

  return <span aria-hidden="true" className="process-map-viewport-bridge" ref={markerRef} />;
}

function ProcessActivityNode({ data }: NodeProps<WorkbenchFlowNode>) {
  const horizontal = data.orientation === "horizontal";
  const nodeRef = useRef<HTMLDivElement>(null);
  const [tooltipSide, setTooltipSide] = useState<"left" | "right">("right");
  const positionTooltip = () => {
    if (nodeRef.current) setTooltipSide(horizontalTooltipSide(nodeRef.current));
  };
  return (
    <div
      aria-label={data.onSelect ? tr(`Review ${data.label}`, `${data.label} prüfen`) : undefined}
      className={`process-node${horizontal ? " is-horizontal" : ""}${data.isHighlighted ? " is-highlighted" : ""}${data.isDimmed ? " is-dimmed" : ""}${data.replayMode ? " is-replay-mode" : ""}${data.replayEventCount ? " is-replay-active" : ""}`}
      onClick={data.onSelect}
      onFocus={positionTooltip}
      onKeyDown={(event) => {
        if (!data.onSelect || (event.key !== "Enter" && event.key !== " ")) return;
        event.preventDefault();
        data.onSelect();
      }}
      onMouseEnter={positionTooltip}
      ref={nodeRef}
      role={data.onSelect ? "button" : undefined}
      tabIndex={data.onSelect ? 0 : undefined}
    >
      <Handle id="target-left" type="target" position={Position.Left} isConnectable={false} />
      <Handle id="target-right" type="target" position={Position.Right} isConnectable={false} />
      <Handle id="target-top" type="target" position={Position.Top} isConnectable={false} />
      <Handle id="target-bottom" type="target" position={Position.Bottom} isConnectable={false} />
      <strong>{data.label}</strong>
      {horizontal && data.replayMode && data.replayEventCount ? (
        <span className="process-node-value is-replay-value">
          {data.replayEventCount.toLocaleString(localeTag())} {tr("events", "Ereignisse")}
        </span>
      ) : null}
      <div aria-hidden="true" className={`process-tooltip${tooltipSide === "left" ? " is-left" : ""}`}>
        <strong>{tr("Activity Info", "Aktivitätsdetails")}</strong>
        <strong>{data.label}</strong>
        <span><b>{tr("Events", "Ereignisse")}</b>{data.count.toLocaleString(localeTag())}</span>
        <span><b>{tr("Items", "Vorgänge")}</b>{data.caseCount.toLocaleString(localeTag())}</span>
        {data.replayMode && <span><b>{tr("This step", "Dieser Schritt")}</b>{(data.replayEventCount ?? 0).toLocaleString(localeTag())} {tr("events", "Ereignisse")}</span>}
        {data.isStart && <em>{tr("Start activity", "Startaktivität")}</em>}
        {data.isEnd && <em>{tr("End activity", "Endaktivität")}</em>}
      </div>
      <Handle id="source-left" type="source" position={Position.Left} isConnectable={false} />
      <Handle id="source-right" type="source" position={Position.Right} isConnectable={false} />
      <Handle id="source-top" type="source" position={Position.Top} isConnectable={false} />
      <Handle id="source-bottom" type="source" position={Position.Bottom} isConnectable={false} />
    </div>
  );
}

function ProcessTerminalNode({ data }: NodeProps<WorkbenchFlowNode>) {
  const horizontal = data.orientation === "horizontal";
  return (
    <div className={`${data.kind === "start" ? "terminal-node start" : "terminal-node end"}${horizontal ? " is-horizontal" : ""}${data.isHighlighted ? " is-highlighted" : ""}${data.isDimmed ? " is-dimmed" : ""}${data.replayMode ? " is-replay-mode" : ""}${data.replayEventCount ? " is-replay-active" : ""}`}>
      {data.kind === "end" && <Handle type="target" position={horizontal ? Position.Left : Position.Top} isConnectable={false} />}
      <span>{data.label}</span>
      {data.kind === "start" && <Handle type="source" position={horizontal ? Position.Right : Position.Bottom} isConnectable={false} />}
    </div>
  );
}

function ProcessEdge({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  style,
  markerEnd,
  label,
  data,
}: EdgeProps) {
  const [hovered, setHovered] = useState(false);
  const [tooltipSide, setTooltipSide] = useState<"left" | "right">("right");
  const edgeData = data as WorkbenchMapEdgeData | undefined;
  const [edgePath, labelX, labelY] = edgeData?.routePoints?.length
    ? routedEdgePath(sourceX, sourceY, targetX, targetY, edgeData.routePoints)
    : getSmoothStepPath({
      sourceX,
      sourceY,
      sourcePosition,
      targetX,
      targetY,
      targetPosition,
      borderRadius: 12,
    });
  const labelText = typeof label === "string" || typeof label === "number" ? String(label) : "";
  const hasVisibleLabel = Boolean(labelText);
  const tokenCount = edgeData?.replayTokenCount ?? 0;
  const queueDotCount = edgeData?.replayQueueDotCount ?? 0;
  const tokenDuration = edgeData?.replayTokenDuration ?? 2.6;
  const replayMode = Boolean(edgeData?.replayMode);
  const delayClass = edgeData?.replayDelayLevel && edgeData.replayDelayLevel !== "normal"
    ? ` is-delay-${edgeData.replayDelayLevel}`
    : "";
  const activeDelay = Boolean(delayClass && edgeData?.replayMode && (edgeData.replayMovingCount || edgeData.replayWaitingCount));
  const showTooltip = (element: Element) => {
    setTooltipSide(horizontalTooltipSide(element));
    setHovered(true);
  };

  return (
    <>
      <g
        className={`process-edge${hovered ? " is-hovered" : ""}${edgeData?.isHighlighted ? " is-highlighted" : ""}${edgeData?.replayMode ? " is-replay-mode" : ""}${edgeData?.replayWaitingCount ? " has-replay-wait" : ""}${edgeData?.replayMovingCount ? " has-replay-move" : ""}${edgeData?.replayPlaying ? " is-replay-playing" : ""}${delayClass}`}
        onMouseEnter={(event) => showTooltip(event.currentTarget)}
        onMouseLeave={() => setHovered(false)}
      >
        <BaseEdge
          id={id}
          markerEnd={markerEnd}
          path={edgePath}
          style={{
            ...style,
            strokeWidth: hovered ? Math.max(Number(style?.strokeWidth ?? 2), 5) : style?.strokeWidth,
          }}
        />
        {replayMode && delayClass ? (
          <path aria-hidden="true" className="process-edge-delay-band" d={edgePath} style={{ opacity: activeDelay ? undefined : 0 }} />
        ) : null}
        {replayMode ? (
          <path
            aria-hidden="true"
            className="process-edge-replay-wait"
            d={edgePath}
            style={{ opacity: edgeData?.replayWaitingCount ? undefined : 0, strokeWidth: edgeData?.replayWaitWidth ?? 0 }}
          />
        ) : null}
        {replayMode ? (
          <path
            aria-hidden="true"
            className={`process-edge-replay-flow${edgeData?.replayMovingCount ? " is-visible" : ""}`}
            d={edgePath}
            style={{
              animationDuration: `${tokenDuration}s`,
              opacity: edgeData?.replayMovingCount ? undefined : 0,
              strokeWidth: edgeData?.replayMoveWidth ?? 0,
            }}
          />
        ) : null}
        {replayMode && Array.from({ length: REPLAY_TOKEN_SLOTS }, (_, index) => {
          const phase = (index + .5) / REPLAY_TOKEN_SLOTS;
          const visible = replayTokenVisible(index, tokenCount);
          return (
            <circle
              aria-hidden="true"
              className={`process-edge-flow-token${visible ? " is-visible" : ""}`}
              key={`flow-token-${index}`}
              r="3.8"
              style={motionPathStyle(edgePath, phase * 100, tokenDuration, -phase * tokenDuration, visible)}
            />
          );
        })}
        {replayMode && Array.from({ length: REPLAY_TOKEN_SLOTS }, (_, index) => {
          const visible = index < queueDotCount;
          return (
            <circle
              aria-hidden="true"
              className={`process-edge-queue-token${visible ? " is-visible" : ""}`}
              key={`queue-token-${index}`}
              r={index === queueDotCount - 1 ? 4.4 : 3.4}
              style={motionPathStyle(edgePath, Math.min(92, 68 + index * 4.5), undefined, undefined, visible)}
            />
          );
        })}
        <path className="process-edge-hit" d={edgePath} />
      </g>
      <EdgeLabelRenderer>
        <div
          className={`process-edge-label${hasVisibleLabel ? "" : " has-no-label"}${hovered ? " is-hovered" : ""}${edgeData?.isHighlighted ? " is-highlighted" : ""}${edgeData?.isDimmed ? " is-dimmed" : ""}${edgeData?.replayMode ? " is-replay-mode" : ""}`}
          style={{ transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px) scale(var(--process-map-label-scale, 1))`, transformOrigin: "center" }}
          aria-label={edgeData && hasVisibleLabel ? tr(
            `Transition from ${edgeData.sourceLabel} to ${edgeData.targetLabel}`,
            `Übergang von ${edgeData.sourceLabel} nach ${edgeData.targetLabel}`,
          ) : undefined}
          onBlur={() => setHovered(false)}
          onFocus={(event) => showTooltip(event.currentTarget)}
          onMouseEnter={(event) => showTooltip(event.currentTarget)}
          onMouseLeave={() => setHovered(false)}
          tabIndex={edgeData && hasVisibleLabel ? 0 : undefined}
        >
          {labelText && <span>{labelText}</span>}
          {activeDelay && labelText && (
            <small className="process-edge-delay-note">{tr(
              `${edgeData?.avgWaitingLabel} average between steps`,
              `${edgeData?.avgWaitingLabel} durchschnittlich zwischen Schritten`,
            )}</small>
          )}
          {edgeData && (
            <div aria-hidden="true" className={`process-edge-tooltip${tooltipSide === "left" ? " is-left" : ""}`}>
              <strong>{tr("Transition", "Übergang")}</strong>
              <span><b>{tr("From", "Von")}</b>{edgeData.sourceLabel}</span>
              <span><b>{tr("To", "Nach")}</b>{edgeData.targetLabel}</span>
              <span><b>{tr("Events", "Ereignisse")}</b>{edgeData.count.toLocaleString(localeTag())}</span>
              <span><b>{tr("Items", "Vorgänge")}</b>{edgeData.caseCount.toLocaleString(localeTag())}</span>
              <span><b>{tr("Avg waiting", "Ø Wartezeit")}</b>{edgeData.avgWaitingLabel}</span>
              <span><b>{tr("Median waiting", "Median-Wartezeit")}</b>{edgeData.medianWaitingLabel}</span>
              {edgeData.replayMode ? (
                <>
                  <span><b>{tr("Moved this window", "In diesem Fenster bewegt")}</b>{(edgeData.replayMovingCount ?? 0).toLocaleString(localeTag())}</span>
                  <span><b>{tr("Waiting now", "Jetzt wartend")}</b>{(edgeData.replayWaitingCount ?? 0).toLocaleString(localeTag())}</span>
                </>
              ) : null}
            </div>
          )}
        </div>
      </EdgeLabelRenderer>
    </>
  );
}

function horizontalTooltipSide(element: Element): "left" | "right" {
  const mapRect = element.closest(".react-flow")?.getBoundingClientRect();
  const elementRect = element.getBoundingClientRect();
  if (!mapRect) return "right";
  return elementRect.left + elementRect.width / 2 > mapRect.left + mapRect.width / 2 ? "left" : "right";
}

function motionPathStyle(path: string, distance: number, duration?: number, delay?: number, visible = true): CSSProperties {
  return {
    animationDelay: delay == null ? undefined : `${delay}s`,
    animationDuration: duration == null ? undefined : `${duration}s`,
    opacity: visible ? 1 : 0,
    offsetDistance: `${distance}%`,
    offsetPath: `path("${path}")`,
  };
}

function replayTokenVisible(index: number, count: number): boolean {
  if (count <= 0) return false;
  if (count >= REPLAY_TOKEN_SLOTS) return true;
  return Array.from({ length: count }, (_, position) => (
    Math.min(REPLAY_TOKEN_SLOTS - 1, Math.floor((position + .5) * REPLAY_TOKEN_SLOTS / count))
  )).includes(index);
}

function routedEdgePath(
  sourceX: number,
  sourceY: number,
  targetX: number,
  targetY: number,
  routePoints: Array<{ x: number; y: number }>,
): [string, number, number] {
  const points = [{ x: sourceX, y: sourceY }, ...routePoints, { x: targetX, y: targetY }]
    .filter((point, index, all) => index === 0 || Math.hypot(point.x - all[index - 1].x, point.y - all[index - 1].y) > 1);
  const segmentLengths = points.slice(1).map((point, index) => Math.hypot(point.x - points[index].x, point.y - points[index].y));
  const labelSegmentIndex = segmentLengths.reduce(
    (longestIndex, length, index) => length > segmentLengths[longestIndex] ? index : longestIndex,
    0,
  );
  const labelStart = points[labelSegmentIndex];
  const labelEnd = points[labelSegmentIndex + 1] ?? labelStart;
  const horizontalSegment = Math.abs(labelEnd.x - labelStart.x) >= Math.abs(labelEnd.y - labelStart.y);
  const label = {
    x: (labelStart.x + labelEnd.x) / 2 + (horizontalSegment ? 0 : 16),
    y: (labelStart.y + labelEnd.y) / 2 + (horizontalSegment ? -18 : 0),
  };
  return [points.map((point, index) => `${index ? "L" : "M"}${point.x},${point.y}`).join(" "), label.x, label.y];
}
