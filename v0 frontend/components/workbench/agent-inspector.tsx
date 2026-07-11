"use client"

import { useState } from "react"
import { ArrowRight, Sparkles, TriangleAlert } from "lucide-react"
import {
  casePrompts,
  edgeByKey,
  edgePrompts,
  formatDuration,
  globalPrompts,
  nodeById,
  nodePrompts,
} from "@/lib/mock-data"
import { useWorkbench } from "@/lib/workbench-context"
import { cn } from "@/lib/utils"

export function AgentInspector() {
  const { selection, askAgent } = useWorkbench()
  const [draft, setDraft] = useState("")

  const evidenceLabel =
    selection.kind === "none" ? undefined : selection.label

  const submit = (q: string) => {
    if (!q.trim()) return
    askAgent(q, evidenceLabel)
    setDraft("")
  }

  return (
    <aside className="flex h-full flex-col overflow-hidden rounded-xl border border-border bg-card">
      <div className="flex items-center gap-2 border-b border-border px-4 py-3">
        <span className="flex size-6 items-center justify-center rounded-md bg-accent text-accent-foreground">
          <Sparkles className="size-3.5" aria-hidden />
        </span>
        <h2 className="text-sm font-semibold">Agent Inspector</h2>
      </div>

      {/* selected evidence context */}
      <div className="border-b border-border px-4 py-3">
        {selection.kind === "none" ? (
          <p className="text-xs leading-relaxed text-muted-foreground">
            Nothing selected. The agent will analyze the full process, or select an activity or transition
            on the map to ground its analysis.
          </p>
        ) : (
          <SelectedEvidence />
        )}
      </div>

      {/* prompts */}
      <div className="flex-1 overflow-auto px-4 py-3">
        <p className="mb-2 font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
          {selection.kind === "none" ? "Ask the agent about this process" : "Contextual questions"}
        </p>
        <div className="flex flex-col gap-1.5">
          {promptsFor(selection).map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => submit(p)}
              className="group flex items-center justify-between gap-2 rounded-lg border border-border bg-card px-3 py-2 text-left text-[13px] leading-snug transition-colors hover:border-accent-strong/50 hover:bg-accent/40"
            >
              <span className="text-pretty">{p}</span>
              <ArrowRight className="size-3.5 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5 group-hover:text-accent-foreground" aria-hidden />
            </button>
          ))}
        </div>
      </div>

      {/* free-form ask */}
      <div className="border-t border-border p-3">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            submit(draft)
          }}
          className="flex items-center gap-2 rounded-lg border border-border bg-background px-2 py-1.5 focus-within:border-accent-strong"
        >
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.nativeEvent.isComposing && (e as unknown as { keyCode: number }).keyCode !== 229) {
                e.preventDefault()
                submit(draft)
              }
            }}
            placeholder="Ask the agent…"
            className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
          />
          <button
            type="submit"
            disabled={!draft.trim()}
            className="inline-flex shrink-0 items-center justify-center rounded-md bg-primary p-1.5 text-primary-foreground transition-opacity hover:opacity-90 disabled:opacity-40"
            aria-label="Ask the agent"
          >
            <ArrowRight className="size-4" aria-hidden />
          </button>
        </form>
      </div>
    </aside>
  )
}

function promptsFor(selection: ReturnType<typeof useWorkbench>["selection"]) {
  if (selection.kind === "node") {
    const n = nodeById.get(selection.id)
    return nodePrompts(n?.label ?? "this activity")
  }
  if (selection.kind === "edge") {
    const from = nodeById.get(selection.source)?.label ?? "source"
    const to = nodeById.get(selection.target)?.label ?? "target"
    return edgePrompts(from, to)
  }
  if (selection.kind === "case") return casePrompts
  return globalPrompts
}

function SelectedEvidence() {
  const { selection } = useWorkbench()

  if (selection.kind === "node") {
    const n = nodeById.get(selection.id)
    if (!n) return null
    return (
      <div>
        <div className="flex items-center gap-2">
          <p className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">Selected activity</p>
          {n.bottleneck && (
            <span className="inline-flex items-center gap-1 rounded-full bg-warn/12 px-1.5 py-0.5 text-[9px] font-medium text-warn">
              <TriangleAlert className="size-2.5" aria-hidden /> bottleneck
            </span>
          )}
        </div>
        <h3 className="mt-1 text-base font-semibold">{n.label}</h3>
        <div className="mt-2 grid grid-cols-2 gap-2">
          <MiniStat label="Events" value={n.count.toLocaleString()} />
          <MiniStat label="Cases" value={n.case_count.toLocaleString()} />
          <MiniStat label="Median self" value={formatDuration(n.median_seconds)} />
          <MiniStat label="Role" value={n.is_start ? "Start" : n.is_end ? "End" : "Activity"} />
        </div>
      </div>
    )
  }

  if (selection.kind === "edge") {
    const e = edgeByKey.get(`${selection.source}->${selection.target}`)
    const from = nodeById.get(selection.source)?.label
    const to = nodeById.get(selection.target)?.label
    if (!e) return null
    return (
      <div>
        <p className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">Selected transition</p>
        <h3 className="mt-1 flex items-center gap-1.5 text-sm font-semibold">
          <span>{from}</span>
          <ArrowRight className="size-3.5 text-muted-foreground" aria-hidden />
          <span>{to}</span>
          {e.rework && (
            <span className="rounded-full bg-warn/12 px-1.5 py-0.5 text-[9px] font-medium text-warn">rework</span>
          )}
        </h3>
        <div className="mt-2 grid grid-cols-2 gap-2">
          <MiniStat label="Cases" value={e.case_count.toLocaleString()} />
          <MiniStat label="Occurrences" value={e.count.toLocaleString()} />
          <MiniStat label="Median wait" value={formatDuration(e.median_waiting_seconds ?? 0)} />
          <MiniStat label="Avg wait" value={formatDuration(e.avg_waiting_seconds ?? 0)} />
        </div>
      </div>
    )
  }

  return null
}

function MiniStat({ label, value }: { label: string; value: string }) {
  return (
    <div className={cn("rounded-lg border border-border bg-secondary/50 px-2.5 py-1.5")}>
      <p className="font-mono text-[9px] uppercase tracking-wide text-muted-foreground">{label}</p>
      <p className="mt-0.5 text-sm font-semibold tracking-tight">{value}</p>
    </div>
  )
}
