"use client"

import { useMemo, useState } from "react"
import { Gauge, Network, Route, TriangleAlert } from "lucide-react"
import { edges, formatMs, nodes, TOTAL_RUNS, type FlowEdge, type FlowNode } from "@/lib/mock-data"
import { cn } from "@/lib/utils"

type Mode = "frequency" | "performance"

const NODE_W = 208
const NODE_H = 64
const MAX_EDGE_COUNT = Math.max(...edges.map((e) => e.count))
const MAX_EDGE_MS = Math.max(...edges.map((e) => e.medianMs))
const MAX_NODE_MS = Math.max(...nodes.map((n) => n.medianMs))

const nodeById = new Map(nodes.map((n) => [n.id, n]))

function freqColor(count: number, max: number) {
  const t = Math.min(1, count / max)
  return `oklch(${0.82 - 0.3 * t} ${0.02 + 0.12 * t} 156)`
}

function perfColor(ms: number, max: number) {
  const t = Math.min(1, ms / max)
  return `oklch(${0.8 - 0.18 * t} ${0.05 + 0.13 * t} ${95 - 52 * t})`
}

type BuiltEdge = FlowEdge & {
  d: string
  lx: number
  ly: number
  width: number
}

function buildEdge(edge: FlowEdge): BuiltEdge {
  const from = nodeById.get(edge.from) as FlowNode
  const to = nodeById.get(edge.to) as FlowNode
  const hw = NODE_W / 2
  const hh = NODE_H / 2

  let p0x: number, p0y: number, p1x: number, p1y: number, p2x: number, p2y: number, p3x: number, p3y: number

  if (edge.rework) {
    // upward retry loop, bowed out to the right
    p0x = from.x + hw
    p0y = from.y
    p3x = to.x + hw
    p3y = to.y
    const bulge = Math.max(p0x, p3x) + 130
    p1x = bulge
    p1y = from.y
    p2x = bulge
    p2y = to.y
  } else if (edge.curve === "over") {
    // bypass, bowed out to the left
    p0x = from.x - hw
    p0y = from.y
    p3x = to.x - hw
    p3y = to.y
    const bulge = Math.min(p0x, p3x) - 110
    p1x = bulge
    p1y = from.y
    p2x = bulge
    p2y = to.y
  } else {
    // default top-to-bottom flow
    p0x = from.x
    p0y = from.y + hh
    p3x = to.x
    p3y = to.y - hh
    const mid = (p0y + p3y) / 2
    p1x = p0x
    p1y = mid
    p2x = p3x
    p2y = mid
  }

  // cubic bezier midpoint (t = 0.5)
  const lx = 0.125 * (p0x + 3 * p1x + 3 * p2x + p3x)
  const ly = 0.125 * (p0y + 3 * p1y + 3 * p2y + p3y)

  return {
    ...edge,
    d: `M ${p0x} ${p0y} C ${p1x} ${p1y}, ${p2x} ${p2y}, ${p3x} ${p3y}`,
    lx,
    ly,
    width: 1.5 + (edge.count / MAX_EDGE_COUNT) * 7,
  }
}

const kindLabel: Record<FlowNode["kind"], string> = {
  endpoint: "endpoint",
  reasoning: "reasoning",
  tool: "tool call",
  checkpoint: "checkpoint",
}

export function ProcessExplorer() {
  const [mode, setMode] = useState<Mode>("frequency")
  const [selected, setSelected] = useState<string | null>("code")
  const [hovered, setHovered] = useState<string | null>(null)

  const builtEdges = useMemo(() => edges.map(buildEdge), [])

  const selectedNode = selected ? nodeById.get(selected) ?? null : null
  const hoveredNode = hovered ? nodeById.get(hovered) ?? null : null
  const incoming = selected ? edges.filter((e) => e.to === selected) : []
  const outgoing = selected ? edges.filter((e) => e.from === selected) : []

  const isConnected = (edge: FlowEdge) =>
    !selected || edge.from === selected || edge.to === selected

  return (
    <div className="grid gap-3 xl:grid-cols-[minmax(0,1fr)_340px]">
      {/* Graph card */}
      <div className="flex h-[640px] flex-col overflow-hidden rounded-xl border border-border bg-card xl:h-[calc(100vh-9.5rem)]">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-4 py-3">
          <div className="flex items-center gap-2">
            <Network className="size-4 text-muted-foreground" />
            <h2 className="text-sm font-semibold">Process map</h2>
            <span className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
              {nodes.length} activities · {edges.length} paths
            </span>
          </div>

          <div className="inline-flex items-center rounded-lg border border-border bg-muted/60 p-0.5">
            <ModeButton icon={Route} label="Frequency" active={mode === "frequency"} onClick={() => setMode("frequency")} />
            <ModeButton icon={Gauge} label="Performance" active={mode === "performance"} onClick={() => setMode("performance")} />
          </div>
        </div>

        <div className="relative flex-1 overflow-auto bg-[radial-gradient(oklch(0.9_0.005_140)_1px,transparent_1px)] [background-size:24px_24px]">
          <svg
            viewBox="0 0 800 1260"
            preserveAspectRatio="xMidYMin meet"
            className="mx-auto h-full min-h-[900px] w-full"
            role="img"
            aria-label="AI agent process flow graph, top to bottom"
          >
            <defs>
              <marker
                id="arrow"
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="6"
                markerHeight="6"
                orient="auto-start-reverse"
              >
                <path d="M 0 1 L 9 5 L 0 9 z" fill="oklch(0.6 0.01 150)" />
              </marker>
            </defs>

            {/* edges */}
            {builtEdges.map((edge) => {
              const color =
                mode === "frequency"
                  ? freqColor(edge.count, MAX_EDGE_COUNT)
                  : perfColor(edge.medianMs, MAX_EDGE_MS)
              const connected = isConnected(edge)
              const label =
                mode === "frequency" ? edge.count.toLocaleString() : formatMs(edge.medianMs)
              return (
                <g key={`${edge.from}-${edge.to}`} opacity={connected ? 1 : 0.12}>
                  <path
                    d={edge.d}
                    fill="none"
                    stroke={color}
                    strokeWidth={edge.width}
                    strokeLinecap="round"
                    strokeDasharray={edge.rework ? "2 8" : undefined}
                    markerEnd="url(#arrow)"
                  />
                  {(edge.count > 250 || (selected && connected)) && (
                    <g>
                      <rect
                        x={edge.lx - label.length * 3.6 - 6}
                        y={edge.ly - 10}
                        width={label.length * 7.2 + 12}
                        height={20}
                        rx={6}
                        fill="oklch(1 0 0)"
                        stroke="oklch(0.91 0.005 140)"
                        strokeWidth={1}
                      />
                      <text
                        x={edge.lx}
                        y={edge.ly + 4}
                        textAnchor="middle"
                        className="font-mono"
                        fontSize={11}
                        fill="oklch(0.4 0.01 150)"
                      >
                        {label}
                      </text>
                    </g>
                  )}
                </g>
              )
            })}

            {/* nodes */}
            {nodes.map((n) => {
              const active = selected === n.id
              const barColor =
                mode === "frequency"
                  ? freqColor(n.count, TOTAL_RUNS)
                  : perfColor(n.medianMs, MAX_NODE_MS)
              return (
                <foreignObject
                  key={n.id}
                  x={n.x - NODE_W / 2}
                  y={n.y - NODE_H / 2}
                  width={NODE_W}
                  height={NODE_H}
                  className="cursor-pointer overflow-visible"
                >
                  <button
                    type="button"
                    onClick={() => setSelected(active ? null : n.id)}
                    onMouseEnter={() => setHovered(n.id)}
                    onMouseLeave={() => setHovered((h) => (h === n.id ? null : h))}
                    className={cn(
                      "flex h-full w-full items-center gap-3 rounded-xl border bg-card pl-3 pr-4 text-left transition-all",
                      active
                        ? "border-foreground shadow-[0_6px_20px_-8px_oklch(0.22_0.01_150/0.45)]"
                        : "border-border hover:border-foreground/40 hover:shadow-[0_4px_14px_-8px_oklch(0.22_0.01_150/0.35)]",
                    )}
                  >
                    <span
                      aria-hidden
                      className="h-9 w-2 shrink-0 rounded-full"
                      style={{ backgroundColor: barColor }}
                    />
                    <span className="min-w-0 flex-1">
                      <span className="flex items-center gap-1.5">
                        <span className="truncate text-[17px] font-semibold leading-tight tracking-tight">
                          {n.label}
                        </span>
                        {n.bottleneck && (
                          <TriangleAlert className="size-3.5 shrink-0 text-[var(--warn)]" />
                        )}
                      </span>
                      <span className="mt-0.5 block font-mono text-[10px] uppercase tracking-wide text-muted-foreground">
                        {kindLabel[n.kind]}
                      </span>
                    </span>
                  </button>
                </foreignObject>
              )
            })}

            {/* hover tooltip: RUNS + timing */}
            {hoveredNode && (
              <foreignObject
                x={hoveredNode.x - 100}
                y={hoveredNode.y - NODE_H / 2 - 46}
                width={200}
                height={40}
                className="pointer-events-none overflow-visible"
              >
                <div className="flex justify-center">
                  <div className="inline-flex items-center gap-2 rounded-lg bg-foreground px-3 py-1.5 shadow-lg">
                    <span className="text-xs font-semibold text-background">
                      {hoveredNode.count.toLocaleString()} runs
                    </span>
                    {hoveredNode.medianMs > 0 && (
                      <span className="font-mono text-[10px] text-background/70">
                        {formatMs(hoveredNode.medianMs)} median
                      </span>
                    )}
                  </div>
                </div>
              </foreignObject>
            )}
          </svg>

          {/* legend */}
          <div className="pointer-events-none sticky bottom-3 left-4 ml-4 mt-[-44px] inline-flex items-center gap-3 rounded-lg border border-border bg-card/90 px-3 py-1.5 backdrop-blur">
            <span className="font-mono text-[9px] uppercase tracking-widest text-muted-foreground">
              {mode === "frequency" ? "Low" : "Fast"}
            </span>
            <span
              className="h-2 w-24 rounded-full"
              style={{
                background:
                  mode === "frequency"
                    ? "linear-gradient(90deg, oklch(0.82 0.02 156), oklch(0.52 0.14 156))"
                    : "linear-gradient(90deg, oklch(0.8 0.05 95), oklch(0.62 0.18 43))",
              }}
            />
            <span className="font-mono text-[9px] uppercase tracking-widest text-muted-foreground">
              {mode === "frequency" ? "High" : "Slow"}
            </span>
          </div>
        </div>
      </div>

      {/* Detail panel */}
      <div className="flex flex-col rounded-xl border border-border bg-card">
        {selectedNode ? (
          <div className="flex h-full flex-col">
            <div className="border-b border-border px-4 py-3">
              <p className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
                {kindLabel[selectedNode.kind]}
              </p>
              <div className="mt-1 flex items-center gap-2">
                <h3 className="text-base font-semibold">{selectedNode.label}</h3>
                {selectedNode.bottleneck && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[var(--warn)]/12 px-2 py-0.5 text-[10px] font-medium text-[var(--warn)]">
                    <TriangleAlert className="size-3" /> bottleneck
                  </span>
                )}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-px bg-border">
              <Stat label="Visits" value={selectedNode.count.toLocaleString()} />
              <Stat
                label="Share of runs"
                value={`${Math.round((selectedNode.count / TOTAL_RUNS) * 100)}%`}
              />
              <Stat
                label="Median self"
                value={selectedNode.medianMs === 0 ? "—" : formatMs(selectedNode.medianMs)}
              />
              <Stat label="Paths" value={`${incoming.length}↓ ${outgoing.length}↑`} />
            </div>

            <div className="flex-1 space-y-4 px-4 py-4">
              <EdgeList title="Incoming" items={incoming} dir="from" mode={mode} />
              <EdgeList title="Outgoing" items={outgoing} dir="to" mode={mode} />
            </div>
          </div>
        ) : (
          <div className="flex h-full flex-col items-center justify-center gap-2 px-6 py-12 text-center">
            <div className="flex size-10 items-center justify-center rounded-full bg-muted">
              <Network className="size-5 text-muted-foreground" />
            </div>
            <p className="text-sm font-medium">Select an activity</p>
            <p className="text-xs leading-relaxed text-muted-foreground">
              Click any step in the map to inspect its frequency, timing, and connected paths. Hover a step to preview its run count.
            </p>
          </div>
        )}
      </div>
    </div>
  )
}

function ModeButton({
  icon: Icon,
  label,
  active,
  onClick,
}: {
  icon: typeof Route
  label: string
  active: boolean
  onClick: () => void
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
        active ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground",
      )}
    >
      <Icon className="size-3.5" />
      {label}
    </button>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="bg-card px-4 py-3">
      <p className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
        {label}
      </p>
      <p className="mt-1 text-lg font-semibold tracking-tight">{value}</p>
    </div>
  )
}

function EdgeList({
  title,
  items,
  dir,
  mode,
}: {
  title: string
  items: FlowEdge[]
  dir: "from" | "to"
  mode: Mode
}) {
  if (items.length === 0) return null
  return (
    <div>
      <p className="mb-2 font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
        {title}
      </p>
      <div className="flex flex-col gap-1.5">
        {items.map((e) => {
          const other = nodeById.get(dir === "from" ? e.from : e.to)
          return (
            <div
              key={`${e.from}-${e.to}`}
              className="flex items-center justify-between rounded-md border border-border px-2.5 py-1.5"
            >
              <span className="flex items-center gap-1.5 text-xs">
                {e.rework && <span className="size-1.5 rounded-full bg-[var(--warn)]" />}
                {other?.label}
              </span>
              <span className="font-mono text-[11px] text-muted-foreground">
                {mode === "frequency" ? e.count.toLocaleString() : formatMs(e.medianMs)}
              </span>
            </div>
          )
        })}
      </div>
    </div>
  )
}
