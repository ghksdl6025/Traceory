import dagre from "dagre";
import { MarkerType, Position, type Edge, type Node } from "@xyflow/react";
import type { ProcessMapEdge, ProcessMapMetric, ProcessMapResponse, ProcessReplayFrame, VariantListResponse } from "../types/api";
import { formatSeconds } from "./profileAdapter";
import { localeTag } from "../locale";

export type WorkbenchMapNodeData = {
  label: string;
  count: number;
  caseCount: number;
  isStart: boolean;
  isEnd: boolean;
  kind: "activity" | "start" | "end";
  isHighlighted?: boolean;
  isDimmed?: boolean;
  replayMode?: boolean;
  replayEventCount?: number;
  orientation?: "horizontal" | "vertical";
  onSelect?: () => void;
};

export type WorkbenchMapEdgeData = {
  sourceLabel: string;
  targetLabel: string;
  count: number;
  caseCount: number;
  avgWaitingSeconds?: number | null;
  avgWaitingLabel: string;
  medianWaitingLabel: string;
  isHighlighted?: boolean;
  isDimmed?: boolean;
  replayMode?: boolean;
  replayMovingCount?: number;
  replayWaitingCount?: number;
  replayMoveWidth?: number;
  replayWaitWidth?: number;
  replayPlaying?: boolean;
  replayTokenCount?: number;
  replayQueueDotCount?: number;
  replayTokenDuration?: number;
  replayDelayLevel?: "normal" | "slow" | "severe";
  routePoints?: Array<{ x: number; y: number }>;
};

export type WorkbenchFlowNode = Node<WorkbenchMapNodeData, "processActivity" | "processTerminal">;

export type WorkbenchMap = {
  nodes: WorkbenchFlowNode[];
  flowEdges: Edge[];
  edges: string[][];
  warnings: string[];
};

const MAX_DRAWN_EDGES = 80;
const NODE_WIDTH = 260;
const NODE_HEIGHT = 68;
const HORIZONTAL_NODE_WIDTH = 156;
const HORIZONTAL_NODE_HEIGHT = 72;

export type ProcessMapDetail = "readable" | "complete";

type EdgePorts = {
  sourceHandle?: string;
  targetHandle?: string;
};

export function adaptProcessMap(
  map: ProcessMapResponse | null,
  metric: ProcessMapMetric,
  topVariantPaths = 5,
  variants: VariantListResponse | null = null,
  focusedLabels: string[] = [],
  orientation: "horizontal" | "vertical" = "vertical",
  detail: ProcessMapDetail = "readable",
): WorkbenchMap {
  if (!map) return { nodes: [], flowEdges: [], edges: [], warnings: [] };
  const model = detail === "complete"
    ? completeEdgeModel(map)
    : variants?.variants.length
    ? selectVariantPathModel(map, variants, topVariantPaths)
    : selectDrawableEdgeModel(map, topVariantPaths);
  const focusSet = new Set(focusedLabels);
  const focusEdgeKeys = new Set(pairs(focusedLabels).map(([source, target]) => edgeKey(source, target)));
  const startIds = new Set(model.startIds);
  const endIds = new Set(model.endIds);
  const focusedStart = focusedLabels[0];
  const focusedEnd = focusedLabels.at(-1);
  if (focusedStart && map.nodes.some((node) => node.id === focusedStart)) startIds.add(focusedStart);
  if (focusedEnd && map.nodes.some((node) => node.id === focusedEnd)) endIds.add(focusedEnd);
  const drawnEdges = [...model.edges];
  for (const edge of map.edges) {
    if (focusEdgeKeys.has(edgeKey(edge.source, edge.target))
      && !drawnEdges.some((drawn) => drawn.source === edge.source && drawn.target === edge.target)) {
      drawnEdges.push(edge);
    }
  }
  const maxCount = Math.max(...drawnEdges.map((edge) => edge.count), 1);
  const maxWaiting = Math.max(...drawnEdges.map((edge) => edge.avg_waiting_seconds ?? 0), 0);
  const positiveWaiting = drawnEdges
    .map((edge) => edge.avg_waiting_seconds ?? 0)
    .filter((value) => value > 0)
    .sort((left, right) => left - right);
  const slowWaiting = percentile(positiveWaiting, .6);
  const severeWaiting = percentile(positiveWaiting, .88);
  const markerSize = detail === "complete" ? 34 : 18;
  const visibleIds = new Set([...drawnEdges.flatMap((edge) => [edge.source, edge.target]), ...startIds, ...endIds]);
  const layout = layoutFlowNodes(map, visibleIds, drawnEdges, startIds, endIds, orientation);
  const nodes = layout.nodes.map((node) => ({
    ...node,
    data: {
      ...node.data,
      isHighlighted: node.data.kind === "start"
        ? Boolean(focusedStart && startIds.has(focusedStart))
        : node.data.kind === "end"
          ? Boolean(focusedEnd && endIds.has(focusedEnd))
          : focusSet.has(node.data.label),
      isDimmed: focusSet.size > 0 && (
        node.data.kind === "start"
          ? !focusedStart || !startIds.has(focusedStart)
          : node.data.kind === "end"
            ? !focusedEnd || !endIds.has(focusedEnd)
            : !focusSet.has(node.data.label)
      ),
    },
  }));
  const activityNodeIds = new Set(nodes.filter((node) => node.data.kind === "activity").map((node) => node.id));
  const flowEdges = drawnEdges.flatMap((edge, index) => {
    if (!activityNodeIds.has(edge.source) || !activityNodeIds.has(edge.target)) return [];
    const waiting = edge.avg_waiting_seconds ?? 0;
    const isHighlighted = focusEdgeKeys.has(edgeKey(edge.source, edge.target));
    const isDimmed = focusSet.size > 0 && !isHighlighted;
    const edgePorts = layout.edgePorts.get(`${edge.source}->${edge.target}`);
    const edgeStroke = isHighlighted
      ? orientation === "horizontal" ? "#1554a8" : "#d97706"
      : metric === "performance" && waiting > 0 && waiting === maxWaiting ? "#d97706" : "#52667d";
    return [{
      id: `${edge.source}->${edge.target}-${index}`,
      source: edge.source,
      sourceHandle: edgePorts?.sourceHandle,
      target: edge.target,
      targetHandle: edgePorts?.targetHandle,
      label: metric === "performance"
        ? formatSeconds(edge.avg_waiting_seconds)
        : edge.count.toLocaleString(localeTag()),
      markerEnd: { type: MarkerType.ArrowClosed, color: edgeStroke, width: markerSize, height: markerSize },
      type: "processEdge",
      data: {
        sourceLabel: edge.source,
        targetLabel: edge.target,
        count: edge.count,
        caseCount: edge.case_count,
        avgWaitingSeconds: edge.avg_waiting_seconds,
        avgWaitingLabel: formatSeconds(edge.avg_waiting_seconds),
        medianWaitingLabel: formatSeconds(edge.median_waiting_seconds),
        replayDelayLevel: waiting > 0 && waiting >= severeWaiting
          ? "severe"
          : waiting > 0 && waiting >= slowWaiting
            ? "slow"
            : "normal",
        isHighlighted,
        isDimmed,
        routePoints: layout.edgeRoutes.get(`${edge.source}->${edge.target}`),
      } satisfies WorkbenchMapEdgeData,
      style: {
        opacity: isDimmed ? 0.18 : 1,
        stroke: edgeStroke,
        strokeWidth: isHighlighted ? 6 : 2.2 + (edge.count / maxCount) * 3.4,
      },
      labelStyle: { fill: "#334155", fontWeight: 700 },
      labelBgStyle: { fill: "#ffffff", fillOpacity: 0.92 },
    }];
  });

  return {
    nodes,
    flowEdges: [...terminalEdges(nodes, layout.edgeRoutes, layout.edgePorts, orientation, markerSize, focusedStart, focusedEnd), ...flowEdges],
    edges: map.edges.map((edge) => [
      edge.source,
      edge.target,
      `${edge.count.toLocaleString(localeTag())}x`,
      formatSeconds(edge.avg_waiting_seconds),
    ]),
    warnings: map.warnings,
  };
}

function selectVariantPathModel(
  map: ProcessMapResponse,
  variants: VariantListResponse,
  topVariantPaths: number,
) {
  const edgeMetrics = new Map(map.edges.map((edge) => [`${edge.source}->${edge.target}`, edge]));
  const edgeCounts = new Map<string, ProcessMapEdge>();
  const startIds = new Set<string>();
  const endIds = new Set<string>();
  for (const variant of variants.variants.slice(0, Math.max(1, topVariantPaths))) {
    const sequence = variant.activity_sequence;
    if (!sequence.length) continue;
    startIds.add(sequence[0]);
    endIds.add(sequence[sequence.length - 1]);
    for (const [source, target] of pairs(sequence)) {
      const key = `${source}->${target}`;
      const metrics = edgeMetrics.get(key);
      const current = edgeCounts.get(key);
      edgeCounts.set(key, {
        source,
        target,
        count: (current?.count ?? 0) + variant.case_count,
        case_count: (current?.case_count ?? 0) + variant.case_count,
        avg_waiting_seconds: metrics?.avg_waiting_seconds ?? null,
        median_waiting_seconds: metrics?.median_waiting_seconds ?? null,
      });
    }
  }
  return {
    edges: [...edgeCounts.values()].sort((a, b) => b.count - a.count || a.source.localeCompare(b.source) || a.target.localeCompare(b.target)),
    startIds,
    endIds,
  };
}

function selectDrawableEdgeModel(map: ProcessMapResponse, topVariantPaths: number) {
  if (!map.edges.length) return { edges: [], startIds: new Set<string>(), endIds: new Set<string>() };
  const limit = Math.min(MAX_DRAWN_EDGES, Math.max(1, topVariantPaths));
  const sorted = [...map.edges]
    .sort((a, b) => b.count - a.count || a.source.localeCompare(b.source) || a.target.localeCompare(b.target))
  const selected = sorted.slice(0, limit);
  const selectedKeys = new Set(selected.map((edge) => `${edge.source}->${edge.target}`));
  const endIds = new Set(map.nodes.filter((node) => node.is_end).map((node) => node.id));

  for (const nodeId of new Set(selected.flatMap((edge) => [edge.source, edge.target]))) {
    if (endIds.has(nodeId) || selected.some((edge) => edge.source === nodeId)) continue;
    const next = sorted.find((edge) => edge.source === nodeId && !selectedKeys.has(`${edge.source}->${edge.target}`));
    if (next) {
      selected.push(next);
      selectedKeys.add(`${next.source}->${next.target}`);
    }
  }
  return {
    edges: selected.slice(0, MAX_DRAWN_EDGES),
    startIds: new Set(map.nodes.filter((node) => node.is_start).map((node) => node.id)),
    endIds: new Set(map.nodes.filter((node) => node.is_end).map((node) => node.id)),
  };
}

function layoutFlowNodes(
  map: ProcessMapResponse,
  visibleIds: Set<string>,
  edges: ProcessMapResponse["edges"],
  startIds: Set<string>,
  endIds: Set<string>,
  orientation: "horizontal" | "vertical",
): {
  nodes: WorkbenchFlowNode[];
  edgeRoutes: Map<string, Array<{ x: number; y: number }>>;
  edgePorts: Map<string, EdgePorts>;
} {
  const horizontal = orientation === "horizontal";
  const nodeWidth = horizontal ? HORIZONTAL_NODE_WIDTH : NODE_WIDTH;
  const nodeHeight = horizontal ? HORIZONTAL_NODE_HEIGHT : NODE_HEIGHT;
  const activityHandles: NonNullable<WorkbenchFlowNode["handles"]> = [
    { id: "target-left", type: "target", position: Position.Left, x: -3, y: nodeHeight / 2 - 3, width: 6, height: 6 },
    { id: "target-right", type: "target", position: Position.Right, x: nodeWidth - 3, y: nodeHeight / 2 - 3, width: 6, height: 6 },
    { id: "target-top", type: "target", position: Position.Top, x: nodeWidth / 2 - 3, y: -3, width: 6, height: 6 },
    { id: "target-bottom", type: "target", position: Position.Bottom, x: nodeWidth / 2 - 3, y: nodeHeight - 3, width: 6, height: 6 },
    { id: "source-left", type: "source", position: Position.Left, x: -3, y: nodeHeight / 2 - 3, width: 6, height: 6 },
    { id: "source-right", type: "source", position: Position.Right, x: nodeWidth - 3, y: nodeHeight / 2 - 3, width: 6, height: 6 },
    { id: "source-top", type: "source", position: Position.Top, x: nodeWidth / 2 - 3, y: -3, width: 6, height: 6 },
    { id: "source-bottom", type: "source", position: Position.Bottom, x: nodeWidth / 2 - 3, y: nodeHeight - 3, width: 6, height: 6 },
  ];
  const graph = new dagre.graphlib.Graph();
  graph.setDefaultEdgeLabel(() => ({}));
  graph.setGraph({ rankdir: horizontal ? "LR" : "TB", nodesep: horizontal ? 72 : 64, ranksep: 64, edgesep: horizontal ? 36 : 24, marginx: 8, marginy: 8 });

  const sourceNodes = map.nodes.filter((node) => visibleIds.has(node.id));
  if (startIds.size) {
    graph.setNode("__start__", { width: 52, height: 52 });
  }
  if (endIds.size) {
    graph.setNode("__end__", { width: 52, height: 52 });
  }
  for (const node of sourceNodes) {
    graph.setNode(node.id, { width: nodeWidth, height: nodeHeight });
  }
  for (const edge of edges) {
    if (visibleIds.has(edge.source) && visibleIds.has(edge.target) && edge.source !== edge.target) {
      graph.setEdge(edge.source, edge.target);
    }
  }
  for (const id of startIds) {
    graph.setEdge("__start__", id);
  }
  for (const id of endIds) {
    graph.setEdge(id, "__end__");
  }
  dagre.layout(graph);

  const edgeRoutes = new Map<string, Array<{ x: number; y: number }>>();
  const edgePorts = new Map<string, EdgePorts>();
  for (const edge of graph.edges()) {
    const points = graph.edge(edge)?.points;
    if (!points?.length) continue;
    const key = `${edge.v}->${edge.w}`;
    edgeRoutes.set(key, points);
    edgePorts.set(key, {
      sourceHandle: edge.v === "__start__" ? undefined : closestHandle("source", graph.node(edge.v), points[0], nodeWidth, nodeHeight),
      targetHandle: edge.w === "__end__" ? undefined : closestHandle("target", graph.node(edge.w), points.at(-1) ?? points[0], nodeWidth, nodeHeight),
    });
  }
  for (const edge of edges.filter((candidate) => candidate.source === candidate.target && visibleIds.has(candidate.source))) {
    const node = graph.node(edge.source);
    if (!node) continue;
    const rightX = node.x + nodeWidth / 2;
    const topY = node.y - nodeHeight / 2;
    const key = `${edge.source}->${edge.target}`;
    edgeRoutes.set(key, [
      { x: rightX + 28, y: node.y },
      { x: rightX + 28, y: topY - 28 },
      { x: node.x, y: topY - 28 },
    ]);
    edgePorts.set(key, { sourceHandle: "source-right", targetHandle: "target-top" });
  }

  const activityNodes: WorkbenchFlowNode[] = sourceNodes.map((node) => {
    const position = graph.node(node.id) ?? { x: 0, y: 0 };
    return {
      id: node.id,
      type: "processActivity",
      ariaLabel: `Review ${node.label}`,
      handles: activityHandles,
      initialHeight: nodeHeight,
      initialWidth: nodeWidth,
      position: {
        x: position.x - nodeWidth / 2,
        y: position.y - nodeHeight / 2,
      },
      sourcePosition: horizontal ? Position.Right : Position.Bottom,
      targetPosition: horizontal ? Position.Left : Position.Top,
      data: {
        label: node.label,
        count: node.count,
        caseCount: node.case_count,
        isStart: startIds.has(node.id),
        isEnd: endIds.has(node.id),
        kind: "activity",
        orientation,
      },
    };
  });
  const terminalNodes: WorkbenchFlowNode[] = [];
  const startPosition = graph.node("__start__");
  if (startPosition) {
    terminalNodes.push({
      id: "__start__",
      type: "processTerminal",
      ariaLabel: "Process start",
      handles: [{
        id: null,
        type: "source",
        position: horizontal ? Position.Right : Position.Bottom,
        x: horizontal ? 49 : 23,
        y: horizontal ? 23 : 49,
        width: 6,
        height: 6,
      }],
      initialHeight: 52,
      initialWidth: 52,
      position: { x: startPosition.x - 29, y: startPosition.y - 29 },
      sourcePosition: horizontal ? Position.Right : Position.Bottom,
      data: { label: "Start", count: startIds.size, caseCount: 0, isStart: true, isEnd: false, kind: "start", orientation },
    });
  }
  const endPosition = graph.node("__end__");
  if (endPosition) {
    terminalNodes.push({
      id: "__end__",
      type: "processTerminal",
      ariaLabel: "Process end",
      handles: [{
        id: null,
        type: "target",
        position: horizontal ? Position.Left : Position.Top,
        x: horizontal ? -3 : 23,
        y: horizontal ? 23 : -3,
        width: 6,
        height: 6,
      }],
      initialHeight: 52,
      initialWidth: 52,
      position: { x: endPosition.x - 29, y: endPosition.y - 29 },
      targetPosition: horizontal ? Position.Left : Position.Top,
      data: { label: "End", count: endIds.size, caseCount: 0, isStart: false, isEnd: true, kind: "end", orientation },
    });
  }
  return { nodes: [...terminalNodes, ...activityNodes], edgeRoutes, edgePorts };
}

function closestHandle(
  type: "source" | "target",
  node: { x: number; y: number } | undefined,
  point: { x: number; y: number },
  nodeWidth: number,
  nodeHeight: number,
): string | undefined {
  if (!node) return undefined;
  const sides = [
    { side: "left", distance: Math.abs(point.x - (node.x - nodeWidth / 2)) },
    { side: "right", distance: Math.abs(point.x - (node.x + nodeWidth / 2)) },
    { side: "top", distance: Math.abs(point.y - (node.y - nodeHeight / 2)) },
    { side: "bottom", distance: Math.abs(point.y - (node.y + nodeHeight / 2)) },
  ];
  const closest = sides.reduce((best, candidate) => candidate.distance < best.distance ? candidate : best);
  return `${type}-${closest.side}`;
}

function terminalEdges(
  nodes: WorkbenchFlowNode[],
  edgeRoutes: Map<string, Array<{ x: number; y: number }>>,
  edgePorts: Map<string, EdgePorts>,
  orientation: "horizontal" | "vertical",
  markerSize: number,
  focusedStart?: string,
  focusedEnd?: string,
): Edge[] {
  return nodes.flatMap((node) => {
    if (node.data.kind !== "activity") return [];
    const edges: Edge[] = [];
    if (node.data.isStart) {
      const isHighlighted = node.data.label === focusedStart;
      const isDimmed = Boolean(focusedStart && !isHighlighted);
      const edgeStroke = isHighlighted ? "#1554a8" : orientation === "horizontal" ? "#52667d" : "#86efac";
      edges.push({
        id: `__start__-${node.id}`,
        source: "__start__",
        target: node.id,
        targetHandle: edgePorts.get(`__start__->${node.id}`)?.targetHandle,
        type: "processEdge",
        label: orientation === "horizontal" ? undefined : "start",
        markerEnd: { type: MarkerType.ArrowClosed, color: edgeStroke, width: markerSize, height: markerSize },
        style: {
          opacity: isDimmed ? 0.18 : 1,
          stroke: edgeStroke,
          strokeWidth: isHighlighted ? 6 : 2.4,
        },
        data: {
          sourceLabel: "Start",
          targetLabel: node.data.label,
          count: node.data.count,
          caseCount: node.data.caseCount,
          avgWaitingLabel: "n/a",
          medianWaitingLabel: "n/a",
          isHighlighted,
          isDimmed,
          routePoints: edgeRoutes.get(`__start__->${node.id}`),
        } satisfies WorkbenchMapEdgeData,
      });
    }
    if (node.data.isEnd) {
      const isHighlighted = node.data.label === focusedEnd;
      const isDimmed = Boolean(focusedEnd && !isHighlighted);
      const edgeStroke = isHighlighted ? "#1554a8" : orientation === "horizontal" ? "#52667d" : "#fca5a5";
      edges.push({
        id: `${node.id}-__end__`,
        source: node.id,
        sourceHandle: edgePorts.get(`${node.id}->__end__`)?.sourceHandle,
        target: "__end__",
        type: "processEdge",
        label: orientation === "horizontal" ? undefined : "end",
        markerEnd: { type: MarkerType.ArrowClosed, color: edgeStroke, width: markerSize, height: markerSize },
        style: {
          opacity: isDimmed ? 0.18 : 1,
          stroke: edgeStroke,
          strokeWidth: isHighlighted ? 6 : 2.4,
        },
        data: {
          sourceLabel: node.data.label,
          targetLabel: "End",
          count: node.data.count,
          caseCount: node.data.caseCount,
          avgWaitingLabel: "n/a",
          medianWaitingLabel: "n/a",
          isHighlighted,
          isDimmed,
          routePoints: edgeRoutes.get(`${node.id}->__end__`),
        } satisfies WorkbenchMapEdgeData,
      });
    }
    return edges;
  });
}

function pairs(sequence: string[]): Array<[string, string]> {
  return sequence.slice(0, -1).map((source, index) => [source, sequence[index + 1]]);
}

function completeEdgeModel(map: ProcessMapResponse) {
  return {
    edges: [...map.edges],
    startIds: new Set(map.nodes.filter((node) => node.is_start).map((node) => node.id)),
    endIds: new Set(map.nodes.filter((node) => node.is_end).map((node) => node.id)),
  };
}

export function decorateProcessMapReplay(
  map: WorkbenchMap,
  frame: ProcessReplayFrame | null,
  playing: boolean,
  frameDurationSeconds = 0.3,
): WorkbenchMap {
  if (!frame) return map;
  const nodeEvents = new Map(frame.nodes.map((node) => [node.activity, node.event_count]));
  const edgeStates = new Map(frame.edges.map((edge) => [edgeKey(edge.source, edge.target), edge]));
  const maxMoving = Math.max(...frame.edges.map((edge) => edge.moving_count), 1);
  const maxWaiting = Math.max(...frame.edges.map((edge) => edge.waiting_count), 1);
  return {
    ...map,
    nodes: map.nodes.map((node) => ({
      ...node,
      data: {
        ...node.data,
        replayMode: true,
        replayEventCount: node.data.kind === "start"
          ? frame.started_case_count
          : node.data.kind === "end"
            ? frame.completed_case_total
            : nodeEvents.get(node.data.label) ?? 0,
      },
    })),
    flowEdges: map.flowEdges.map((edge) => {
      const data = edge.data as WorkbenchMapEdgeData | undefined;
      const state = data ? edgeStates.get(edgeKey(data.sourceLabel, data.targetLabel)) : undefined;
      const moving = state?.moving_count ?? 0;
      const waiting = state?.waiting_count ?? 0;
      const active = moving > 0 || waiting > 0;
      return {
        ...edge,
        label: "",
        data: {
          ...data,
          replayMode: true,
          replayMovingCount: moving,
          replayWaitingCount: waiting,
          replayMoveWidth: moving ? 3.25 + moving / maxMoving * 3.75 : 0,
          replayWaitWidth: waiting ? 4 + waiting / maxWaiting * 6 : 0,
          replayPlaying: playing,
          replayTokenCount: moving ? Math.max(1, Math.min(6, Math.ceil(moving / maxMoving * 6))) : 0,
          replayQueueDotCount: waiting ? Math.max(2, Math.min(6, Math.ceil(waiting / maxWaiting * 6))) : 0,
          replayTokenDuration: Math.max(0.24, frameDurationSeconds * 2.4),
        },
        style: {
          ...edge.style,
          opacity: active ? 1 : 0.45,
          stroke: active ? "#52667d" : "#aeb9c6",
          strokeWidth: active ? 2.4 : 1.7,
        },
        markerEnd: typeof edge.markerEnd === "object"
          ? { ...edge.markerEnd, color: active ? "#52667d" : "#aeb9c6" }
          : {
              type: MarkerType.ArrowClosed,
              color: active ? "#52667d" : "#aeb9c6",
              width: 18,
              height: 18,
            },
      };
    }),
  };
}

function edgeKey(source: string, target: string): string {
  return `${source}\u0000${target}`;
}

function percentile(values: number[], ratio: number): number {
  if (!values.length) return Number.POSITIVE_INFINITY;
  return values[Math.min(values.length - 1, Math.max(0, Math.floor((values.length - 1) * ratio)))];
}
