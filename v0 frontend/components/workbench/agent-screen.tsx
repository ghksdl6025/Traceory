"use client"

import { useState } from "react"
import {
  ArrowRight,
  Beaker,
  CircleCheck,
  Lightbulb,
   listChecksPlaceholder,
  Loader2,
  Microscope,
  Search,
  ShieldAlert,
  Sparkles,
  Target,
  TrendingUp,
  Wrench,
} from "lucide-react"
import { globalPrompts, type AgentReport } from "@/lib/mock-data"
import { useWorkbench } from "@/lib/workbench-context"
import { cn } from "@/lib/utils"

export function AgentScreen() {
  const { phase, progressStep, question, report, runId, selection, askAgent, setScreen } = useWorkbench()
  const [draft, setDraft] = useState("")

  const evidenceLabel = selection.kind === "none" ? undefined : selection.label

  const submit = (q: string) => {
    if (!q.trim()) return
    askAgent(q, evidenceLabel)
    setDraft("")
  }

  return (
    <div className="mx-auto h-full w-full max-w-3xl overflow-auto px-6 py-6">
      {/* ask section */}
      <section className="mb-5">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            submit(draft)
          }}
          className="flex items-center gap-2 rounded-xl border border-border bg-card px-3 py-2 focus-within:border-accent-strong"
        >
          <Search className="size-4 text-muted-foreground" aria-hidden />
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.nativeEvent.isComposing && (e as unknown as { keyCode: number }).keyCode !== 229) {
                e.preventDefault()
                submit(draft)
              }
            }}
            placeholder="Ask the process analyst a question…"
            className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
          />
          <button
            type="submit"
            disabled={!draft.trim()}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground transition-opacity hover:opacity-90 disabled:opacity-40"
          >
            Analyze
          </button>
        </form>

        <div className="mt-2.5 flex flex-wrap gap-1.5">
          {globalPrompts.map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => submit(p)}
              className="rounded-full border border-border bg-card px-2.5 py-1 text-xs text-muted-foreground transition-colors hover:border-accent-strong/50 hover:bg-accent/40 hover:text-foreground"
            >
              {p}
            </button>
          ))}
        </div>

        {evidenceLabel && (
          <p className="mt-2.5 inline-flex items-center gap-1.5 rounded-lg bg-accent px-2.5 py-1 text-xs text-accent-foreground">
            <Target className="size-3.5" aria-hidden />
            Grounded on: {evidenceLabel}
          </p>
        )}
      </section>

      {phase === "idle" && !report && <EmptyState />}

      {(phase === "queued" || phase === "running") && (
        <RunningState question={question} progressStep={progressStep} runId={runId} phase={phase} />
      )}

      {phase === "completed" && report && (
        <ReportView report={report} runId={runId} onGoToActions={() => setScreen("actions")} />
      )}
    </div>
  )
}

function EmptyState() {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-border bg-card px-6 py-16 text-center">
      <span className="flex size-10 items-center justify-center rounded-full bg-accent text-accent-foreground">
        <Sparkles className="size-5" aria-hidden />
      </span>
      <p className="text-sm font-medium">Ask the process analyst</p>
      <p className="max-w-sm text-pretty text-xs leading-relaxed text-muted-foreground">
        Every answer is presented as an evidence-based analysis grounded in the process map, cases, and
        statistics — not a generic chat reply.
      </p>
    </div>
  )
}

function RunningState({
  question,
  progressStep,
  runId,
  phase,
}: {
  question: string
  progressStep: string
  runId: string
  phase: string
}) {
  const steps = [
    "Collecting process evidence…",
    "Checking bottlenecks and waiting times…",
    "Scanning for rework and deviations…",
    "Preparing recommendation…",
  ]
  const currentIdx = steps.indexOf(progressStep)
  return (
    <div className="rounded-xl border border-border bg-card p-5">
      <div className="mb-4 flex items-center justify-between">
        <p className="text-sm font-medium text-pretty">{question}</p>
        <span className="ml-3 inline-flex shrink-0 items-center gap-1.5 rounded-full border border-accent-strong/30 bg-accent px-2.5 py-1 text-[11px] font-medium text-accent-foreground">
          <Loader2 className="size-3 animate-spin" aria-hidden />
          {phase === "queued" ? "Queued" : "Running"}
        </span>
      </div>
      <ol className="flex flex-col gap-2.5">
        {steps.map((s, i) => {
          const done = currentIdx > i
          const active = currentIdx === i
          return (
            <li key={s} className="flex items-center gap-2.5 text-sm">
              {done ? (
                <CircleCheck className="size-4 text-ok" aria-hidden />
              ) : active ? (
                <Loader2 className="size-4 animate-spin text-accent-strong" aria-hidden />
              ) : (
                <span className="size-4 rounded-full border border-border" aria-hidden />
              )}
              <span className={cn(done ? "text-muted-foreground" : active ? "text-foreground" : "text-muted-foreground/60")}>{s}</span>
            </li>
          )
        })}
      </ol>
      <p className="mt-4 font-mono text-[10px] text-muted-foreground">{runId}</p>
    </div>
  )
}

const CARD_META: { key: keyof AgentReport; label: string; icon: typeof Target; tone?: "warn" | "ok" }[] = [
  { key: "finding", label: "Finding", icon: Target },
  { key: "evidence", label: "Evidence", icon: Microscope },
  { key: "likely_cause", label: "Likely cause", icon: Search },
  { key: "impact", label: "Impact", icon: TrendingUp },
  { key: "recommendation", label: "Recommendation", icon: Lightbulb },
  { key: "automation_opportunity", label: "Automation opportunity", icon: Wrench },
  { key: "safety_note", label: "Safety / risk note", icon: ShieldAlert, tone: "warn" },
  { key: "next_step", label: "Suggested next step", icon: ArrowRight, tone: "ok" },
]

function ReportView({ report, runId, onGoToActions }: { report: AgentReport; runId: string; onGoToActions: () => void }) {
  return (
    <article className="overflow-hidden rounded-xl border border-border bg-card">
      <header className="flex items-start justify-between gap-3 border-b border-border bg-secondary/40 px-5 py-4">
        <div>
          <p className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">Analysis report</p>
          <h2 className="mt-1 text-pretty text-base font-semibold leading-snug">{report.question}</h2>
        </div>
        <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-ok/30 bg-ok/10 px-2.5 py-1 text-[11px] font-medium text-ok">
          <CircleCheck className="size-3" aria-hidden />
          Completed
        </span>
      </header>

      <div className="divide-y divide-border">
        {CARD_META.map((meta) => {
          const value = report[meta.key]
          return (
            <div key={meta.key} className="flex gap-3 px-5 py-3.5">
              <span
                className={cn(
                  "mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-lg",
                  meta.tone === "warn" ? "bg-warn/12 text-warn" : meta.tone === "ok" ? "bg-ok/12 text-ok" : "bg-accent text-accent-foreground",
                )}
              >
                <meta.icon className="size-4" aria-hidden />
              </span>
              <div className="min-w-0 flex-1">
                <p className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">{meta.label}</p>
                {Array.isArray(value) ? (
                  <ul className="mt-1.5 flex flex-col gap-1">
                    {value.map((item, i) => (
                      <li key={i} className="flex items-start gap-2 text-sm leading-relaxed">
                        <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-accent-strong" aria-hidden />
                        <span className="text-pretty">{item}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-1 text-pretty text-sm leading-relaxed">{value as string}</p>
                )}
              </div>
            </div>
          )
        })}
      </div>

      {(report.linked_action_id || report.has_tool_proposal) && (
        <div className="flex items-center justify-between gap-3 border-t border-border bg-secondary/40 px-5 py-3">
          <p className="text-xs text-muted-foreground">
            {report.has_tool_proposal
              ? "The agent proposed a new analysis capability."
              : "The agent prepared a follow-up action for your approval."}
          </p>
          <button
            type="button"
            onClick={onGoToActions}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground transition-opacity hover:opacity-90"
          >
            Review in Actions
            <ArrowRight className="size-3.5" aria-hidden />
          </button>
        </div>
      )}

      <p className="px-5 pb-3 font-mono text-[10px] text-muted-foreground">{runId} · evidence-based analysis</p>
    </article>
  )
}
