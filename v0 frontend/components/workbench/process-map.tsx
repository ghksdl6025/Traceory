"use client"

import { useLayoutEffect, useMemo, useRef, useState } from "react"
import { Gauge, Maximize2, Minus, Network, Plus, Route, TriangleAlert } from "lucide-react"
import {
  edges,
  formatDuration,
  nodes,
  type ProcessMapEdge,
  type ProcessMapNode,
} from "@/lib/mock-data"
import { useWorkbench } from "@/lib/workbench-context"
import { cn } from "@/lib/utils"

type Mode = "frequency" | "performance"

const VIEW_W = 800
const VIEW_H = 1180
const NODE_W = 210
const NODE_H = 66

const MAX_EDGE_COUNT = Math.max(...edges.map((e) => e.count))
const MAX_WAIT = Math.max(...edges.map((e) => e.median_waiting_seconds ?? 0))
const MAX_NODE_COUNT = Math.max(...nodes.map((n) => n.count))

const nodeById = new Map(nodes.map((n) => [n.id, n]))

function freqColor(count: number, max: number) {
  const t = Math.min(1, count / max)
  return `oklch(${0.84 - 0.32 * t} ${0.01 + 0.1 * t} 214)`
}
function perfColor(seconds: number, max: number) {
  const t = Math.min(1, seconds / max)
  return `oklch(${0.8 - 0.16 * t} ${0.05 + 0.14 * t} ${210 - 150 * t})`
}

type BuiltEdge = ProcessMapEdge & { d: string; lx: number; ly: number; width: number }

function buildEdge(edge: ProcessMapEdge): BuiltEdge {
  const from = nodeById.get(edge.source) as ProcessMapNode
  const to = nodeById.get(edge.target) as ProcessMapNode
  const hw = NODE_W / 2
  const hh = NODE_H / 2
  let p0x: number, p0y: number, p1x: number, p1y: number, p2x: number, p2y: number, p3x: number, p3y: number

  if (edge.rework) {
    p0x = from.x + hw
    p0y = from.y
    p3x = to.x + hw
    p3y = to.y
    const bulge = Math.max(p0x, p3x) + 120
    p1x = bulge
    p1y = from.y
    p2x = bulge
    p2y = to.y
  } else if (edge.curve === "over") {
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
  const lx = 0.125 * (p0x + 3 * p1x + 3 * p2x + p3x)
  const ly = 0.125 * (p0y + 3 * p1y + 3 * p2y + p3y)
  return {
    ...edge,
    d: `M ${p0x} ${p0y} C ${p1x} ${p1y}, ${p2x} ${p2y}, ${p3x} ${p3y}`,
    lx,
    ly,
    width: 2 + (edge.count / MAX_EDGE_COUNT) * 7,
  }
}

export function ProcessMap() {
  const { selection, setSelection } = useWorkbench()
  const [mode, setMode] = useState<Mode>("frequency")
  const [hovered, setHovered] = useState<string | null>(null)
  const [activityDetail, setActivityDetail] = useState(100)
  const [pathDetail, setPathDetail] = useState(100)
  const [zoom, setZoom] = useState(0.62)

  const containerRef = useRef<HTMLDivElement>(null)

  const fit = () => {
    const el = containerRef.current
    if (!el) return
    const z = Math.min((el.clientHeight - 32) / VIEW_H, (el.clientWidth - 32) / VIEW_W)
    setZoom(Math.max(0.4, Math.min(1.4, z)))
    el.scrollTo({ top: 0, left: 0 })
  }

  useLayoutEffect(() => {
    fit()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // detail filtering
  const visibleNodeIds = useMemo(() => {
    const sorted = [...nodes].sort((a, b) => b.count - a.count)
    const keep = Math.max(3, Math.round((nodes.length * activityDetail) / 100))
    const set = new Set(sorted.slice(0, keep).map((n) => n.id))
    nodes.forEach((n) => {
      if (n.is_start || n.is_end) set.add(n.id)
    })
    return set
  }, [activityDetail])

  const builtEdges = useMemo(() => {
    const sorted = [...edges].sort((a, b) => b.count - a.count)
    const keep = Math.max(1, Math.round((edges.length * pathDetail) / 100))
    const kept = new Set(sorted.slice(0, keep).map((e) => `${e.source}->${e.target}`))
    return edges
      .filter(
        (e) =>
          kept.has(`${e.source}->${e.target}`) &&
          visibleNodeIds.has(e.source) &&
          visibleNodeIds.has(e.target),
      )
      .map(buildEdge)
  }, [pathDetail, visibleNodeIds])

  const selectedNodeId = selection.kind === "node" ? selection.id : null
  const selectedEdgeKey = selection.kind === "edge" ? `${selection.source}->${selection.target}` : null

  const relatedToSelection = (e: ProcessMapEdge) => {
    if (selection.kind === "node") return e.source === selection.id || e.target === selection.id
    if (selection.kind === "edge") return e.source === selection.source && e.target === selection.target
    return true
  }

  const hoveredNode = hovered ? nodeById.get(hovered) ?? null : null

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-xl border border-border bg-card">
      {/* toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-4 py-2.5">
        <div className="flex items-center gap-2">
          <Network className="size-4 text-muted-foreground" aria-hidden />
          <h2 className="text-sm font-semibold">Process map</h2>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <SliderControl label="Activities" value={activityDetail} onChange={setActivityDetail} />
          <SliderControl label="Paths" value={pathDetail} onChange={setPathDetail} />

          <div className="inline-flex items-center rounded-lg border border-border bg-muted/60 p-0.5">
            <ModeButton icon={Route} label="Frequency" active={mode === "frequency"} onClick={() => setMode("frequency")} />
            <ModeButton icon={Gauge} label="Performance" active={mode === "performance"} onClick={() => setMode("performance")} />
          </div>

          <div className="inline-flex items-center rounded-lg border border-border bg-card">
            <IconBtn label="Zoom out" onClick={() => setZoom((z) => Math.max(0.4, z - 0.12))}>
              <Minus className="size-3.5" />
            </IconBtn>
            <IconBtn label="Fit to screen" onClick={fit}>
              <Maximize2 className="size-3.5" />
            </IconBtn>
            <IconBtn label="Zoom in" onClick={() => setZoom((z) => Math.min(1.4, z + 0.12))}>
              <Plus className="size-3.5" />
            </IconBtn>
          </div>
        </div>
      </div>

      {/* canvas */}
      <div
        ref={containerRef}
        className="relative flex-1 overflow-auto bg-[radial-gradient(oklch(0.9_0.004_220)_1px,transparent_1px)] [background-size:22px_22px]"
        onClick={(e) => {
          if (e.target === e.currentTarget) setSelection({ kind: "none" })
        }}
      >
        <svg
          width={VIEW_W * zoom}
          height={VIEW_H * zoom}
          viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
          className="mx-auto"
          role="img"
          aria-label="Purchase-to-Pay process map, top to bottom"
        >
          <defs>
            <marker id="arrow-map" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
              <path d="M 0 1 L 9 5 L 0 9 z" fill="oklch(0.55 0.02 220)" />
            </marker>
          </defs>

          {/* edges */}
          {builtEdges.map((edge) => {
            const key = `${edge.source}->${edge.target}`
            const color = mode === "frequency" ? freqColor(edge.count, MAX_EDGE_COUNT) : perfColor(edge.median_waiting_seconds ?? 0, MAX_WAIT)
            const related = relatedToSelection(edge)
            const active = selectedEdgeKey === key
            const label = mode === "frequency" ? `${edge.case_count} cases` : `median ${formatDuration(edge.median_waiting_seconds ?? 0)}`
            const showLabel = active || edge.count > 200 || (selection.kind !== "none" && related)
            return (
              <g key={key} opacity={related ? 1 : 0.12}>
                <path
                  d={edge.d}
                  fill="none"
                  stroke={active ? "oklch(0.62 0.1 214)" : color}
                  strokeWidth={active ? edge.width + 2 : edge.width}
                  strokeLinecap="round"
                  strokeDasharray={edge.rework ? "2 8" : undefined}
                  markerEnd="url(#arrow-map)"
                />
                {/* wide invisible hit area */}
                <path
                  d={edge.d}
                  fill="none"
                  stroke="transparent"
                  strokeWidth={18}
                  className="cursor-pointer"
                  onClick={() =>
                    setSelection({
                      kind: "edge",
                      source: edge.source,
                      target: edge.target,
                      label: `${nodeById.get(edge.source)?.label} → ${nodeById.get(edge.target)?.label}`,
                    })
                  }
                />
                {showLabel && (
                  <g className="pointer-events-none">
                    <rect x={edge.lx - label.length * 3.3 - 6} y={edge.ly - 10} width={label.length * 6.6 + 12} height={20} rx={6} fill="oklch(1 0 0)" stroke={active ? "oklch(0.62 0.1 214)" : "oklch(0.92 0.004 220)"} />
                    <text x={edge.lx} y={edge.ly + 4} textAnchor="middle" className="font-mono" fontSize={11} fill="oklch(0.4 0.01 230)">
                      {label}
                    </text>
                  </g>
                )}
              </g>
            )
          })}

          {/* nodes */}
          {nodes.filter((n) => visibleNodeIds.has(n.id)).map((n) => {
            const active = selectedNodeId === n.id
            const isEndpoint = n.is_start || n.is_end
            const barColor = mode === "frequency" ? freqColor(n.count, MAX_NODE_COUNT) : perfColor(n.median_seconds, Math.max(...nodes.map((x) => x.median_seconds)))
            return (
              <foreignObject key={n.id} x={n.x - NODE_W / 2} y={n.y - NODE_H / 2} width={NODE_W} height={NODE_H} className="overflow-visible">
                <button
                  type="button"
                  onClick={() => setSelection(active ? { kind: "none" } : { kind: "node", id: n.id, label: n.label })}
                  onMouseEnter={() => setHovered(n.id)}
                  onMouseLeave={() => setHovered((h) => (h === n.id ? null : h))}
                  className={cn(
                    "flex h-full w-full items-center gap-3 border bg-card pl-3 pr-3 text-left transition-all",
                    isEndpoint ? "rounded-full" : "rounded-xl",
                    active
                      ? "border-accent-strong shadow-[0_6px_20px_-8px_oklch(0.62_0.1_214/0.55)] ring-1 ring-accent-strong"
                      : "border-border hover:border-accent-strong/50 hover:shadow-[0_4px_14px_-8px_oklch(0.4_0.02_230/0.4)]",
                  )}
                >
                  <span aria-hidden className="h-9 w-2 shrink-0 rounded-full" style={{ backgroundColor: isEndpoint ? "oklch(0.62 0.1 214)" : barColor }} />
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center gap-1.5">
                      <span className="truncate text-[16px] font-semibold leading-tight tracking-tight">{n.label}</span>
                      {n.bottleneck && <TriangleAlert className="size-3.5 shrink-0 text-warn" aria-hidden />}
                    </span>
                    <span className="mt-0.5 block font-mono text-[10px] text-muted-foreground">
                      {n.count.toLocaleString()} events · {n.case_count.toLocaleString()} cases
                    </span>
                  </span>
                  {n.is_start && <span className="shrink-0 rounded-full bg-ok/15 px-1.5 py-0.5 text-[9px] font-semibold uppercase text-ok">start</span>}
                  {n.is_end && <span className="shrink-0 rounded-full bg-primary/10 px-1.5 py-0.5 text-[9px] font-semibold uppercase text-primary">end</span>}
                </button>
              </foreignObject>
            )
          })}

          {/* hover tooltip */}
          {hoveredNode && (
            <foreignObject x={hoveredNode.x - 100} y={hoveredNode.y - NODE_H / 2 - 44} width={200} height={38} className="pointer-events-none overflow-visible">
              <div className="flex justify-center">
                <div className="inline-flex items-center gap-2 rounded-lg bg-foreground px-3 py-1.5 shadow-lg">
                  <span className="text-xs font-semibold text-background">{hoveredNode.case_count.toLocaleString()} cases</span>
                  {hoveredNode.median_seconds > 0 && (
                    <span className="font-mono text-[10px] text-background/70">{formatDuration(hoveredNode.median_seconds)} median</span>
                  )}
                </div>
              </div>
            </foreignObject>
          )}
        </svg>

        {/* legend */}
        <div className="pointer-events-none absolute bottom-3 left-4 inline-flex items-center gap-3 rounded-lg border border-border bg-card/90 px-3 py-1.5 backdrop-blur">
          <span className="font-mono text-[9px] uppercase tracking-widest text-muted-foreground">{mode === "frequency" ? "Low" : "Fast"}</span>
          <span
            className="h-2 w-24 rounded-full"
            style={{
              background:
                mode === "frequency"
                  ? "linear-gradient(90deg, oklch(0.84 0.01 214), oklch(0.52 0.11 214))"
                  : "linear-gradient(90deg, oklch(0.8 0.05 210), oklch(0.64 0.19 60))",
            }}
          />
          <span className="font-mono text-[9px] uppercase tracking-widest text-muted-foreground">{mode === "frequency" ? "High" : "Slow"}</span>
        </div>
      </div>
    </div>
  )
}

function ModeButton({ icon: Icon, label, active, onClick }: { icon: typeof Route; label: string; active: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
        active ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground",
      )}
    >
      <Icon className="size-3.5" aria-hidden />
      {label}
    </button>
  )
}

function IconBtn({ label, onClick, children }: { label: string; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className="flex size-8 items-center justify-center text-muted-foreground transition-colors hover:text-foreground"
    >
      {children}
    </button>
  )
}

function SliderControl({ label, value, onChange }: { label: string; value: number; onChange: (v: number) => void }) {
  return (
    <label className="hidden items-center gap-2 rounded-lg border border-border bg-card px-2.5 py-1 lg:flex">
      <span className="font-mono text-[10px] uppercase tracking-wide text-muted-foreground">{label}</span>
      <input
        type="range"
        min={20}
        max={100}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="h-1 w-16 cursor-pointer accent-[var(--accent-strong)]"
        aria-label={`${label} detail`}
      />
    </label>
  )
}
