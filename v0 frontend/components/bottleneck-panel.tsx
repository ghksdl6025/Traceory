import { TriangleAlert } from "lucide-react"
import { bottlenecks, formatMs, TOTAL_RUNS } from "@/lib/mock-data"
import { cn } from "@/lib/utils"

const severityStyles: Record<string, string> = {
  high: "bg-[var(--warn)] text-[color:oklch(1_0_0)]",
  medium: "bg-[var(--chart-3)] text-[color:oklch(0.25_0.02_90)]",
  low: "bg-muted text-muted-foreground",
}

const MAX_P95 = Math.max(...bottlenecks.map((b) => b.p95Ms))

export function BottleneckPanel() {
  return (
    <section className="flex flex-col rounded-xl border border-border bg-card">
      <div className="flex items-center gap-2 border-b border-border px-4 py-3">
        <TriangleAlert className="size-4 text-[var(--warn)]" />
        <h2 className="text-sm font-semibold">Bottlenecks &amp; delays</h2>
        <span className="ml-auto font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
          ranked by impact
        </span>
      </div>

      <div className="divide-y divide-border">
        {bottlenecks.map((b) => (
          <div key={b.step} className="px-4 py-3">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span
                    className={cn(
                      "rounded px-1.5 py-0.5 font-mono text-[9px] font-semibold uppercase tracking-wide",
                      severityStyles[b.severity],
                    )}
                  >
                    {b.severity}
                  </span>
                  <p className="truncate text-sm font-medium">{b.step}</p>
                </div>
                <p className="mt-1 text-xs text-muted-foreground">{b.issue}</p>
              </div>
              <div className="shrink-0 text-right">
                <p className="font-mono text-sm font-semibold">{formatMs(b.p95Ms)}</p>
                <p className="font-mono text-[10px] uppercase tracking-wide text-muted-foreground">
                  p95
                </p>
              </div>
            </div>

            <div className="mt-2.5 flex items-center gap-3">
              <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted">
                <div
                  className="h-full rounded-full bg-[var(--warn)]"
                  style={{ width: `${(b.p95Ms / MAX_P95) * 100}%` }}
                />
              </div>
              <span className="font-mono text-[10px] text-muted-foreground">
                {formatMs(b.medianMs)} med · {Math.round((b.affected / TOTAL_RUNS) * 100)}% runs
              </span>
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}
