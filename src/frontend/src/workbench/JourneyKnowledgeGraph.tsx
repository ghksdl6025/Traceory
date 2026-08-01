import { useEffect, useMemo, useState } from "react";
import { Background, Controls, MarkerType, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import { getJourneyKnowledgeGraph } from "../api/journeys";
import type { KnowledgeGraphResponse } from "../types/api";
import { tr } from "../locale";

export function JourneyKnowledgeGraph({
  journeyId,
  candidateId,
  refreshToken,
}: {
  journeyId: string;
  candidateId: string | null;
  refreshToken: number;
}) {
  const [graph, setGraph] = useState<KnowledgeGraphResponse | null>();

  useEffect(() => {
    getJourneyKnowledgeGraph(journeyId).then(setGraph).catch(() => setGraph(null));
  }, [journeyId, refreshToken]);

  const view = useMemo(() => {
    if (!graph || !candidateId) return { nodes: [], edges: [] };
    const processId = `process:${candidateId}`;
    const direct = graph.edges.filter((edge) => edge.source === processId);
    const included = new Set([processId, ...direct.map((edge) => edge.target)]);
    const related = graph.edges.filter(
      (edge) => edge.kind === "validated_relationship"
        && included.has(edge.source)
        && included.has(edge.target),
    );
    const visibleNodes = graph.nodes.filter((node) => included.has(node.node_id));
    const columns = { process: 0, file: 340, missing_data: 680 };
    const counts = { process: 0, file: 0, missing_data: 0 };
    return {
      nodes: visibleNodes.map<Node>((node) => ({
        id: node.node_id,
        position: { x: columns[node.kind], y: counts[node.kind]++ * 110 },
        data: { label: node.kind === "process" && node.evidence_score != null
          ? `${node.label} · ${node.evidence_score}%`
          : node.label },
        className: `journey-graph-node ${node.kind}`,
      })),
      edges: [...direct, ...related].map<Edge>((edge) => ({
        id: edge.edge_id,
        source: edge.source,
        target: edge.target,
        label: edge.label,
        markerEnd: { type: MarkerType.ArrowClosed },
        className: `journey-graph-edge ${edge.kind}`,
      })),
    };
  }, [candidateId, graph]);

  if (graph === undefined) return <div className="journey-graph-loading">{tr("Building the relationship map...", "Beziehungsübersicht wird erstellt...")}</div>;
  if (graph === null) return null;
  if (!view.nodes.length) return null;
  return (
    <section className="journey-knowledge-graph">
      <h3>{tr("How the files form this process", "So bilden die Dateien diesen Prozess")}</h3>
      <ReactFlow edges={view.edges} fitView fitViewOptions={{ padding: 0.25 }} nodes={view.nodes} nodesDraggable={false}>
        <Background gap={18} size={1} />
        <Controls showInteractive={false} />
      </ReactFlow>
    </section>
  );
}
