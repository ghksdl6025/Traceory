import {
  BaseEdge,
  EdgeLabelRenderer,
  getSmoothStepPath,
  Handle,
  Position,
  type EdgeProps,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useState } from "react";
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

function ProcessActivityNode({ data }: NodeProps<WorkbenchFlowNode>) {
  return (
    <div
      aria-label={data.onSelect ? tr(`Review ${data.label}`, `${data.label} prüfen`) : undefined}
      className={`process-node${data.isHighlighted ? " is-highlighted" : ""}${data.isDimmed ? " is-dimmed" : ""}`}
      onClick={data.onSelect}
      onKeyDown={(event) => {
        if (!data.onSelect || (event.key !== "Enter" && event.key !== " ")) return;
        event.preventDefault();
        data.onSelect();
      }}
      role={data.onSelect ? "button" : undefined}
      tabIndex={data.onSelect ? 0 : undefined}
    >
      <Handle type="target" position={Position.Top} isConnectable={false} />
      <strong>{data.label}</strong>
      <div aria-hidden="true" className="process-tooltip">
        <strong>{tr("Activity Info", "Aktivitätsdetails")}</strong>
        <strong>{data.label}</strong>
        <span><b>{tr("Events", "Ereignisse")}</b>{data.count.toLocaleString(localeTag())}</span>
        <span><b>{tr("Items", "Vorgänge")}</b>{data.caseCount.toLocaleString(localeTag())}</span>
        {data.isStart && <em>{tr("Start activity", "Startaktivität")}</em>}
        {data.isEnd && <em>{tr("End activity", "Endaktivität")}</em>}
      </div>
      <Handle type="source" position={Position.Bottom} isConnectable={false} />
    </div>
  );
}

function ProcessTerminalNode({ data }: NodeProps<WorkbenchFlowNode>) {
  return (
    <div className={`${data.kind === "start" ? "terminal-node start" : "terminal-node end"}${data.isDimmed ? " is-dimmed" : ""}`}>
      {data.kind === "end" && <Handle type="target" position={Position.Top} isConnectable={false} />}
      <span>{data.label}</span>
      {data.kind === "start" && <Handle type="source" position={Position.Bottom} isConnectable={false} />}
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

  return (
    <>
      <g
        className={`process-edge${hovered ? " is-hovered" : ""}${edgeData?.isHighlighted ? " is-highlighted" : ""}`}
        onMouseEnter={() => setHovered(true)}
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
        <path className="process-edge-hit" d={edgePath} />
      </g>
      <EdgeLabelRenderer>
        <div
          className={`process-edge-label${hovered ? " is-hovered" : ""}${edgeData?.isHighlighted ? " is-highlighted" : ""}${edgeData?.isDimmed ? " is-dimmed" : ""}`}
          style={{ transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)` }}
          onMouseEnter={() => setHovered(true)}
          onMouseLeave={() => setHovered(false)}
        >
          {labelText}
          {edgeData && (
            <div aria-hidden="true" className="process-edge-tooltip">
              <strong>{tr("Transition", "Übergang")}</strong>
              <span><b>{tr("From", "Von")}</b>{edgeData.sourceLabel}</span>
              <span><b>{tr("To", "Nach")}</b>{edgeData.targetLabel}</span>
              <span><b>{tr("Events", "Ereignisse")}</b>{edgeData.count.toLocaleString(localeTag())}</span>
              <span><b>{tr("Items", "Vorgänge")}</b>{edgeData.caseCount.toLocaleString(localeTag())}</span>
              <span><b>{tr("Avg waiting", "Ø Wartezeit")}</b>{edgeData.avgWaitingLabel}</span>
              <span><b>{tr("Median waiting", "Median-Wartezeit")}</b>{edgeData.medianWaitingLabel}</span>
            </div>
          )}
        </div>
      </EdgeLabelRenderer>
    </>
  );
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
  const label = points[Math.floor(points.length / 2)];
  return [points.map((point, index) => `${index ? "L" : "M"}${point.x},${point.y}`).join(" "), label.x, label.y];
}
