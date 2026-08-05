import dagre from "dagre";
import { MarkerType, Position, type Edge, type Node } from "@xyflow/react";
import type { ProcessMapEdge, ProcessMapMetric, ProcessMapResponse, VariantListResponse } from "../types/api";
import { formatSeconds } from "./profileAdapter";

export type WorkbenchMapNodeData = {
  label: string;
  count: number;
  caseCount: number;
  isStart: boolean;
  isEnd: boolean;
  kind: "activity" | "start" | "end";
  isHighlighted?: boolean;
  isDimmed?: boolean;
  onSelect?: () => void;
};

export type WorkbenchMapEdgeData = {
  sourceLabel: string;
  targetLabel: string;
  count: number;
  caseCount: number;
  avgWaitingLabel: string;
  medianWaitingLabel: string;
  isHighlighted?: boolean;
  isDimmed?: boolean;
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

export function adaptProcessMap(
  map: ProcessMapResponse | null,
  metric: ProcessMapMetric,
  topVariantPaths = 5,
  variants: VariantListResponse | null = null,
  focusedLabels: string[] = [],
): WorkbenchMap {
  if (!map) return { nodes: [], flowEdges: [], edges: [], warnings: [] };
  const model = variants?.variants.length
    ? selectVariantPathModel(map, variants, topVariantPaths)
    : selectDrawableEdgeModel(map, topVariantPaths);
  const focusSet = new Set(focusedLabels);
  const focusEdge = focusedLabels.length > 1
    ? map.edges.find((edge) => edge.source === focusedLabels[0] && edge.target === focusedLabels[1])
    : undefined;
  const drawnEdges = focusEdge && !model.edges.some((edge) => edge.source === focusEdge.source && edge.target === focusEdge.target)
    ? [...model.edges, focusEdge]
    : model.edges;
  const maxCount = Math.max(...drawnEdges.map((edge) => edge.count), 1);
  const maxWaiting = Math.max(...drawnEdges.map((edge) => edge.avg_waiting_seconds ?? 0), 0);
  const visibleIds = new Set([...drawnEdges.flatMap((edge) => [edge.source, edge.target]), ...model.startIds, ...model.endIds]);
  const layout = layoutFlowNodes(map, visibleIds, drawnEdges, model.startIds, model.endIds);
  const nodes = layout.nodes.map((node) => ({
    ...node,
    data: {
      ...node.data,
      isHighlighted: focusSet.has(node.data.label),
      isDimmed: focusSet.size > 0 && !focusSet.has(node.data.label),
    },
  }));
  const activityNodeIds = new Set(nodes.filter((node) => node.data.kind === "activity").map((node) => node.id));
  const flowEdges = drawnEdges.flatMap((edge, index) => {
    if (!activityNodeIds.has(edge.source) || !activityNodeIds.has(edge.target) || edge.source === edge.target) return [];
    const waiting = edge.avg_waiting_seconds ?? 0;
    const isHighlighted = focusedLabels.length > 1 && edge.source === focusedLabels[0] && edge.target === focusedLabels[1];
    const isDimmed = focusSet.size > 0 && !isHighlighted;
    return [{
      id: `${edge.source}->${edge.target}-${index}`,
      source: edge.source,
      target: edge.target,
      label: metric === "performance"
        ? formatSeconds(edge.avg_waiting_seconds)
        : edge.count.toLocaleString(),
      markerEnd: { type: MarkerType.ArrowClosed },
      type: "processEdge",
      data: {
        sourceLabel: edge.source,
        targetLabel: edge.target,
        count: edge.count,
        caseCount: edge.case_count,
        avgWaitingLabel: formatSeconds(edge.avg_waiting_seconds),
        medianWaitingLabel: formatSeconds(edge.median_waiting_seconds),
        isHighlighted,
        isDimmed,
        routePoints: layout.edgeRoutes.get(`${edge.source}->${edge.target}`),
      } satisfies WorkbenchMapEdgeData,
      style: {
        opacity: isDimmed ? 0.18 : 1,
        stroke: isHighlighted || (metric === "performance" && waiting > 0 && waiting === maxWaiting) ? "#d97706" : "#334155",
        strokeWidth: isHighlighted ? 6 : 1.4 + (edge.count / maxCount) * 4,
      },
      labelStyle: { fill: "#334155", fontWeight: 700 },
      labelBgStyle: { fill: "#ffffff", fillOpacity: 0.92 },
    }];
  });

  return {
    nodes,
    flowEdges: [...terminalEdges(nodes), ...flowEdges],
    edges: map.edges.map((edge) => [
      edge.source,
      edge.target,
      `${edge.count.toLocaleString()}x`,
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
): { nodes: WorkbenchFlowNode[]; edgeRoutes: Map<string, Array<{ x: number; y: number }>> } {
  const graph = new dagre.graphlib.Graph();
  graph.setDefaultEdgeLabel(() => ({}));
  graph.setGraph({ rankdir: "TB", nodesep: 64, ranksep: 64, edgesep: 28, marginx: 8, marginy: 8 });

  const sourceNodes = map.nodes.filter((node) => visibleIds.has(node.id));
  if (startIds.size) {
    graph.setNode("__start__", { width: 52, height: 52 });
  }
  if (endIds.size) {
    graph.setNode("__end__", { width: 52, height: 52 });
  }
  for (const node of sourceNodes) {
    graph.setNode(node.id, { width: NODE_WIDTH, height: NODE_HEIGHT });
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
  for (const edge of graph.edges()) {
    if (edge.v === "__start__" || edge.w === "__end__") continue;
    const points = graph.edge(edge)?.points;
    if (points?.length) edgeRoutes.set(`${edge.v}->${edge.w}`, points);
  }

  const activityNodes: WorkbenchFlowNode[] = sourceNodes.map((node) => {
    const position = graph.node(node.id) ?? { x: 0, y: 0 };
    return {
      id: node.id,
      type: "processActivity",
      ariaLabel: `Review ${node.label}`,
      position: {
        x: position.x - NODE_WIDTH / 2,
        y: position.y - NODE_HEIGHT / 2,
      },
      sourcePosition: Position.Bottom,
      targetPosition: Position.Top,
      data: {
        label: node.label,
        count: node.count,
        caseCount: node.case_count,
        isStart: startIds.has(node.id),
        isEnd: endIds.has(node.id),
        kind: "activity",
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
      position: { x: startPosition.x - 29, y: startPosition.y - 29 },
      sourcePosition: Position.Bottom,
      data: { label: "Start", count: startIds.size, caseCount: 0, isStart: true, isEnd: false, kind: "start" },
    });
  }
  const endPosition = graph.node("__end__");
  if (endPosition) {
    terminalNodes.push({
      id: "__end__",
      type: "processTerminal",
      ariaLabel: "Process end",
      position: { x: endPosition.x - 29, y: endPosition.y - 29 },
      targetPosition: Position.Top,
      data: { label: "End", count: endIds.size, caseCount: 0, isStart: false, isEnd: true, kind: "end" },
    });
  }
  return { nodes: [...terminalNodes, ...activityNodes], edgeRoutes };
}

function terminalEdges(nodes: WorkbenchFlowNode[]): Edge[] {
  return nodes.flatMap((node) => {
    if (node.data.kind !== "activity") return [];
    const edges: Edge[] = [];
    if (node.data.isStart) {
      edges.push({
        id: `__start__-${node.id}`,
        source: "__start__",
        target: node.id,
        type: "processEdge",
        label: "start",
        markerEnd: { type: MarkerType.ArrowClosed },
        style: { stroke: "#86efac", strokeWidth: 2 },
        data: {
          sourceLabel: "Start",
          targetLabel: node.data.label,
          count: node.data.count,
          caseCount: node.data.caseCount,
          avgWaitingLabel: "n/a",
          medianWaitingLabel: "n/a",
        } satisfies WorkbenchMapEdgeData,
      });
    }
    if (node.data.isEnd) {
      edges.push({
        id: `${node.id}-__end__`,
        source: node.id,
        target: "__end__",
        type: "processEdge",
        label: "end",
        markerEnd: { type: MarkerType.ArrowClosed },
        style: { stroke: "#fca5a5", strokeWidth: 2 },
        data: {
          sourceLabel: node.data.label,
          targetLabel: "End",
          count: node.data.count,
          caseCount: node.data.caseCount,
          avgWaitingLabel: "n/a",
          medianWaitingLabel: "n/a",
        } satisfies WorkbenchMapEdgeData,
      });
    }
    return edges;
  });
}

function pairs(sequence: string[]): Array<[string, string]> {
  return sequence.slice(0, -1).map((source, index) => [source, sequence[index + 1]]);
}
