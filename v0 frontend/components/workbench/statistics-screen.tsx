"use client"

import { Sparkles } from "lucide-react"
import { formatDuration, logProfile } from "@/lib/mock-data"
import { useWorkbench } from "@/lib/workbench-context"

export function StatisticsScreen() {
  const { askAgent } = useWorkbench()

  const overview = [
    { label: "Cases", value: logProfile.case_count.toLocaleString() },
    { label: "Events", value: logProfile.event_count.toLocaleString() },
    { label: "Activities", value: String(logProfile.activity_count) },
    { label: "Avg case duration", value: `${logProfile.avg_case_duration_days} d` },
    { label: "Median case duration", value: `${logProfile.median_case_duration_days} d` },
    {
      label: "Time range",
      value: `${logProfile.time_range.start} → ${logProfile.time_range.end}`,
      wide: true,
    },
  ]

  const maxActivity = Math.max(...logProfile.top_activities.map((a) => a.count))
  const maxBottleneck = Math.max(...logProfile.simple_bottleneck_candidates.map((b) => b.median_seconds))

  return (
    <div className="mx-auto h-full w-full max-w-5xl overflow-auto px-6 py-6">
      <div className="mb-5 flex items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight">Statistics</h2>
          <p className="text-sm text-muted-foreground">Summary of the imported event log.</p>
        </div>
        <AskButton onClick={() => askAgent("Summarize the key statistics and what stands out.")}>
          Ask agent about this log
        </AskButton>
      </div>

      {/* overview */}
      <div className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-3">
        {overview.map((o) => (
          <div key={o.label} className={o.wide ? "col-span-2 sm:col-span-1" : ""}>
            <div className="rounded-xl border border-border bg-card px-4 py-3">
              <p className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">{o.label}</p>
              <p className="mt-1 text-lg font-semibold tracking-tight">{o.value}</p>
            </div>
          </div>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* top activities */}
        <Section
          title="Top activities"
          action={<AskButton small onClick={() => askAgent("Which activities dominate the process and why?")}>Ask</AskButton>}
        >
          <ul className="flex flex-col gap-2.5">
            {logProfile.top_activities.map((a) => (
              <li key={a.activity}>
                <div className="mb-1 flex items-center justify-between text-sm">
                  <span>{a.activity}</span>
                  <span className="font-mono text-xs text-muted-foreground">{a.count.toLocaleString()}</span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-secondary">
                  <div className="h-full rounded-full bg-accent-strong" style={{ width: `${(a.count / maxActivity) * 100}%` }} />
                </div>
              </li>
            ))}
          </ul>
        </Section>

        {/* top variants */}
        <Section
          title="Top variants"
          action={<AskButton small onClick={() => askAgent("Where does rework appear across the top variants?")}>Ask</AskButton>}
        >
          <ul className="flex flex-col gap-2">
            {logProfile.top_variants.map((v, i) => (
              <li key={v.variant} className="flex items-center justify-between rounded-lg border border-border px-3 py-2 text-sm">
                <span className="flex items-center gap-2">
                  <span className="font-mono text-[10px] text-muted-foreground">#{i + 1}</span>
                  {v.variant}
                </span>
                <span className="flex items-center gap-2 font-mono text-xs text-muted-foreground">
                  {v.count.toLocaleString()}
                  <span className="rounded bg-secondary px-1.5 py-0.5">{v.share}%</span>
                </span>
              </li>
            ))}
          </ul>
        </Section>

        {/* bottleneck candidates */}
        <Section
          title="Bottleneck candidates"
          action={<AskButton small onClick={() => askAgent("What are the main bottlenecks and how do we fix them?")}>Ask</AskButton>}
        >
          <ul className="flex flex-col gap-2.5">
            {logProfile.simple_bottleneck_candidates.map((b) => (
              <li key={b.label}>
                <div className="mb-1 flex items-center justify-between text-sm">
                  <span className="text-pretty">{b.label}</span>
                  <span className="font-mono text-xs text-warn">{formatDuration(b.median_seconds)}</span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-secondary">
                  <div className="h-full rounded-full bg-warn" style={{ width: `${(b.median_seconds / maxBottleneck) * 100}%` }} />
                </div>
                <p className="mt-0.5 font-mono text-[10px] text-muted-foreground">{b.affected.toLocaleString()} cases affected</p>
              </li>
            ))}
          </ul>
        </Section>

        {/* validation */}
        <Section
          title="Validation issues"
          action={<AskButton small onClick={() => askAgent("Which cases should be reviewed based on validation issues?")}>Ask</AskButton>}
        >
          <ul className="flex flex-col gap-1.5">
            {logProfile.validation_issues.map((issue, i) => (
              <li key={i} className="flex items-start gap-2 text-sm">
                <span
                  className={
                    "mt-1.5 size-1.5 shrink-0 rounded-full " +
                    (issue.severity === "error" ? "bg-destructive" : issue.severity === "warning" ? "bg-warn" : "bg-muted-foreground")
                  }
                  aria-hidden
                />
                <span className="text-pretty leading-relaxed">{issue.message}</span>
              </li>
            ))}
          </ul>
        </Section>
      </div>
    </div>
  )
}

function Section({ title, action, children }: { title: string; action?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="rounded-xl border border-border bg-card p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold">{title}</h3>
        {action}
      </div>
      {children}
    </section>
  )
}

function AskButton({ children, onClick, small }: { children: React.ReactNode; onClick: () => void; small?: boolean }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={
        "inline-flex items-center gap-1.5 rounded-lg border border-border bg-card font-medium text-foreground transition-colors hover:border-accent-strong/50 hover:bg-accent/40 " +
        (small ? "px-2 py-1 text-[11px]" : "px-3 py-1.5 text-xs")
      }
    >
      <Sparkles className={small ? "size-3" : "size-3.5"} aria-hidden />
      {children}
    </button>
  )
}
