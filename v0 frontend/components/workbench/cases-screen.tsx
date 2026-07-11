"use client"

import { useMemo, useState } from "react"
import { ArrowRight, ChevronDown, Search, Sparkles, TriangleAlert } from "lucide-react"
import { casePrompts, cases, type CaseEvent } from "@/lib/mock-data"
import { useWorkbench } from "@/lib/workbench-context"
import { cn } from "@/lib/utils"

export function CasesScreen() {
  const { askAgent } = useWorkbench()
  const [query, setQuery] = useState("")
  const [selectedId, setSelectedId] = useState(cases[0].id)

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return cases
    return cases.filter((c) => c.id.toLowerCase().includes(q) || c.variantLabel.toLowerCase().includes(q))
  }, [query])

  const selected = cases.find((c) => c.id === selectedId) ?? cases[0]

  return (
    <div className="grid h-full min-h-0 grid-cols-1 gap-3 p-3 lg:grid-cols-[280px_minmax(0,1fr)_260px]">
      {/* case list */}
      <div className="flex min-h-0 flex-col overflow-hidden rounded-xl border border-border bg-card">
        <div className="border-b border-border p-2.5">
          <div className="flex items-center gap-2 rounded-lg border border-border bg-background px-2.5 py-1.5 focus-within:border-accent-strong">
            <Search className="size-3.5 text-muted-foreground" aria-hidden />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search cases…"
              className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
            />
          </div>
        </div>
        <ul className="flex-1 overflow-auto p-2">
          {filtered.map((c) => {
            const active = c.id === selectedId
            return (
              <li key={c.id}>
                <button
                  type="button"
                  onClick={() => setSelectedId(c.id)}
                  className={cn(
                    "mb-1 w-full rounded-lg border px-3 py-2 text-left transition-colors",
                    active ? "border-accent-strong bg-accent/40" : "border-transparent hover:bg-secondary",
                  )}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs font-semibold">{c.id}</span>
                    {c.outlier && <TriangleAlert className="size-3.5 text-warn" aria-hidden />}
                  </div>
                  <p className="mt-0.5 truncate text-xs text-muted-foreground">{c.variantLabel}</p>
                  <p className="mt-1 font-mono text-[10px] text-muted-foreground">
                    {c.events} events · {c.duration_days} d
                  </p>
                </button>
              </li>
            )
          })}
          {filtered.length === 0 && (
            <li className="px-3 py-6 text-center text-xs text-muted-foreground">No cases match &ldquo;{query}&rdquo;.</li>
          )}
        </ul>
      </div>

      {/* timeline */}
      <div className="flex min-h-0 flex-col overflow-hidden rounded-xl border border-border bg-card">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3">
          <div className="flex items-center gap-2">
            <h2 className="font-mono text-sm font-semibold">{selected.id}</h2>
            {selected.outlier && (
              <span className="inline-flex items-center gap-1 rounded-full bg-warn/12 px-2 py-0.5 text-[10px] font-medium text-warn">
                <TriangleAlert className="size-3" aria-hidden /> outlier
              </span>
            )}
          </div>
          <div className="flex items-center gap-3 font-mono text-[11px] text-muted-foreground">
            <span>{selected.variantLabel}</span>
            <span className="h-3 w-px bg-border" />
            <span>{selected.duration_days} d</span>
            <span className="h-3 w-px bg-border" />
            <span>{selected.start} → {selected.end}</span>
          </div>
        </div>
        <div className="flex-1 overflow-auto px-4 py-4">
          <ol className="relative ml-2 border-l border-border">
            {selected.timeline.map((ev, i) => (
              <TimelineItem key={i} ev={ev} last={i === selected.timeline.length - 1} />
            ))}
          </ol>
        </div>
      </div>

      {/* case agent prompts */}
      <div className="flex min-h-0 flex-col overflow-hidden rounded-xl border border-border bg-card">
        <div className="flex items-center gap-2 border-b border-border px-4 py-3">
          <span className="flex size-6 items-center justify-center rounded-md bg-accent text-accent-foreground">
            <Sparkles className="size-3.5" aria-hidden />
          </span>
          <h2 className="text-sm font-semibold">Ask about this case</h2>
        </div>
        <div className="flex-1 overflow-auto px-3 py-3">
          <div className="flex flex-col gap-1.5">
            {casePrompts.map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => askAgent(p, `Case ${selected.id} (${selected.variantLabel})`)}
                className="group flex items-center justify-between gap-2 rounded-lg border border-border bg-card px-3 py-2 text-left text-[13px] leading-snug transition-colors hover:border-accent-strong/50 hover:bg-accent/40"
              >
                <span className="text-pretty">{p}</span>
                <ArrowRight className="size-3.5 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5 group-hover:text-accent-foreground" aria-hidden />
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}

function TimelineItem({ ev, last }: { ev: CaseEvent; last: boolean }) {
  const [open, setOpen] = useState(false)
  const hasAttrs = Object.keys(ev.attributes).length > 0
  return (
    <li className={cn("ml-4", last ? "pb-0" : "pb-4")}>
      <span
        className="absolute -left-[6.5px] mt-1.5 size-3 rounded-full border-2 border-card bg-accent-strong"
        aria-hidden
      />
      <button
        type="button"
        onClick={() => hasAttrs && setOpen((o) => !o)}
        className="flex w-full items-start justify-between gap-2 text-left"
      >
        <div>
          <p className="text-sm font-medium">{ev.activity}</p>
          <p className="mt-0.5 font-mono text-[11px] text-muted-foreground">
            {ev.timestamp} · {ev.resource}
          </p>
        </div>
        {hasAttrs && (
          <ChevronDown className={cn("mt-1 size-4 shrink-0 text-muted-foreground transition-transform", open && "rotate-180")} aria-hidden />
        )}
      </button>
      {open && hasAttrs && (
        <dl className="mt-2 grid grid-cols-2 gap-1.5 rounded-lg border border-border bg-secondary/50 p-2.5">
          {Object.entries(ev.attributes).map(([k, v]) => (
            <div key={k}>
              <dt className="font-mono text-[9px] uppercase tracking-wide text-muted-foreground">{k}</dt>
              <dd className="text-xs">{v}</dd>
            </div>
          ))}
        </dl>
      )}
    </li>
  )
}
