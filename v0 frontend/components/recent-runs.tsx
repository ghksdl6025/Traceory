import { formatMs, recentRuns, type Run } from "@/lib/mock-data"
import { cn } from "@/lib/utils"

const statusStyles: Record<Run["status"], string> = {
  success: "bg-[var(--accent-strong)]",
  deviated: "bg-[var(--chart-3)]",
  failed: "bg-[var(--warn)]",
}

const statusLabel: Record<Run["status"], string> = {
  success: "success",
  deviated: "deviated",
  failed: "failed",
}

export function RecentRuns() {
  return (
    <section className="flex flex-col overflow-hidden rounded-xl border border-border bg-card">
      <div className="flex items-center gap-2 border-b border-border px-4 py-3">
        <h2 className="text-sm font-semibold">Recent runs</h2>
        <span className="ml-auto font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
          live feed
        </span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] text-left">
          <thead>
            <tr className="border-b border-border font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
              <th className="px-4 py-2 font-normal">Run</th>
              <th className="px-4 py-2 font-normal">Task</th>
              <th className="px-4 py-2 font-normal">Model</th>
              <th className="px-4 py-2 text-right font-normal">Steps</th>
              <th className="px-4 py-2 text-right font-normal">Duration</th>
              <th className="px-4 py-2 font-normal">Status</th>
              <th className="px-4 py-2 text-right font-normal">Started</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {recentRuns.map((run) => (
              <tr key={run.id} className="transition-colors hover:bg-muted/50">
                <td className="px-4 py-2.5 font-mono text-xs text-muted-foreground">{run.id}</td>
                <td className="px-4 py-2.5 text-sm font-medium">{run.task}</td>
                <td className="px-4 py-2.5 font-mono text-xs text-muted-foreground">{run.model}</td>
                <td className="px-4 py-2.5 text-right font-mono text-xs">{run.steps}</td>
                <td className="px-4 py-2.5 text-right font-mono text-xs">
                  {formatMs(run.durationMs)}
                </td>
                <td className="px-4 py-2.5">
                  <span className="inline-flex items-center gap-1.5 text-xs">
                    <span className={cn("size-2 rounded-full", statusStyles[run.status])} />
                    {statusLabel[run.status]}
                  </span>
                </td>
                <td className="px-4 py-2.5 text-right font-mono text-xs text-muted-foreground">
                  {run.startedAt}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
