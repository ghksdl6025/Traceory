import { ChevronRight, GitBranch } from "lucide-react"
import { formatMs, variants } from "@/lib/mock-data"
import { cn } from "@/lib/utils"

export function VariantList() {
  return (
    <section className="flex flex-col rounded-xl border border-border bg-card">
      <div className="flex items-center gap-2 border-b border-border px-4 py-3">
        <GitBranch className="size-4 text-muted-foreground" />
        <h2 className="text-sm font-semibold">Execution variants</h2>
        <span className="ml-auto font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
          {variants.length} paths
        </span>
      </div>

      <div className="divide-y divide-border">
        {variants.map((v) => (
          <div key={v.id} className="px-4 py-3">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <span
                  className={cn(
                    "size-2 rounded-full",
                    v.conformant ? "bg-[var(--accent-strong)]" : "bg-[var(--warn)]",
                  )}
                />
                <p className="text-sm font-medium">{v.label}</p>
                {!v.conformant && (
                  <span className="rounded bg-[var(--warn)]/12 px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wide text-[var(--warn)]">
                    deviation
                  </span>
                )}
              </div>
              <span className="font-mono text-xs text-muted-foreground">{formatMs(v.medianMs)}</span>
            </div>

            <div className="mt-2 flex flex-wrap items-center gap-1 text-muted-foreground">
              {v.path.map((step, i) => (
                <span key={`${v.id}-${i}`} className="flex items-center gap-1">
                  <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-[10px] text-foreground/70">
                    {step}
                  </span>
                  {i < v.path.length - 1 && <ChevronRight className="size-3" />}
                </span>
              ))}
            </div>

            <div className="mt-2.5 flex items-center gap-3">
              <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted">
                <div
                  className={cn(
                    "h-full rounded-full",
                    v.conformant ? "bg-[var(--accent-strong)]" : "bg-[var(--warn)]",
                  )}
                  style={{ width: `${v.share}%` }}
                />
              </div>
              <span className="w-24 shrink-0 text-right font-mono text-[10px] text-muted-foreground">
                {v.count.toLocaleString()} · {v.share}%
              </span>
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}
