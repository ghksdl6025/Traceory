"use client"

import { useState } from "react"
import { CheckCircle2, FileSpreadsheet, Info, ShieldCheck, TriangleAlert, UploadCloud, XCircle } from "lucide-react"
import { detectedColumns, logProfile, LOG_NAME } from "@/lib/mock-data"
import { useWorkbench } from "@/lib/workbench-context"
import { cn } from "@/lib/utils"

const severityStyle = {
  info: { icon: Info, cls: "text-muted-foreground" },
  warning: { icon: TriangleAlert, cls: "text-warn" },
  error: { icon: XCircle, cls: "text-destructive" },
} as const

export function ImportScreen() {
  const { setImported } = useWorkbench()
  const [uploaded, setUploaded] = useState(false)
  const [dragging, setDragging] = useState(false)

  return (
    <div className="mx-auto flex h-full w-full max-w-3xl flex-col justify-center gap-6 px-6 py-10">
      <div className="text-center">
        <h2 className="text-balance text-xl font-semibold tracking-tight">Upload a CSV event log</h2>
        <p className="mx-auto mt-2 max-w-md text-pretty text-sm leading-relaxed text-muted-foreground">
          Your log is processed by the local backend. The agent receives process evidence, not raw
          uncontrolled business data.
        </p>
      </div>

      {!uploaded ? (
        <button
          type="button"
          onClick={() => setUploaded(true)}
          onDragOver={(e) => {
            e.preventDefault()
            setDragging(true)
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault()
            setDragging(false)
            setUploaded(true)
          }}
          className={cn(
            "flex flex-col items-center justify-center gap-3 rounded-2xl border-2 border-dashed bg-card px-6 py-16 text-center transition-colors",
            dragging ? "border-accent-strong bg-accent/40" : "border-border hover:border-accent-strong/50",
          )}
        >
          <span className="flex size-14 items-center justify-center rounded-full bg-accent text-accent-foreground">
            <UploadCloud className="size-6" aria-hidden />
          </span>
          <span className="text-sm font-medium">Drop your CSV here, or click to browse</span>
          <span className="text-xs text-muted-foreground">Expecting Case ID, Activity, and Timestamp columns</span>
        </button>
      ) : (
        <div className="flex flex-col gap-5">
          <div className="flex items-center gap-3 rounded-xl border border-border bg-card px-4 py-3">
            <FileSpreadsheet className="size-5 text-accent-strong" aria-hidden />
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium">{LOG_NAME}</p>
              <p className="font-mono text-xs text-muted-foreground">
                {logProfile.case_count.toLocaleString()} cases · {logProfile.event_count.toLocaleString()} events ·{" "}
                {logProfile.activity_count} activities
              </p>
            </div>
            <CheckCircle2 className="size-5 text-ok" aria-hidden />
          </div>

          <section>
            <h3 className="mb-2 font-mono text-[11px] uppercase tracking-widest text-muted-foreground">
              Detected columns
            </h3>
            <div className="overflow-hidden rounded-xl border border-border bg-card">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border text-left text-xs text-muted-foreground">
                    <th className="px-4 py-2 font-medium">Role</th>
                    <th className="px-4 py-2 font-medium">Column</th>
                    <th className="px-4 py-2 font-medium">Sample</th>
                  </tr>
                </thead>
                <tbody>
                  {detectedColumns.map((c) => (
                    <tr key={c.column} className="border-b border-border last:border-0">
                      <td className="px-4 py-2">
                        <span
                          className={cn(
                            "inline-flex items-center rounded-md px-1.5 py-0.5 text-[11px] font-medium",
                            c.role === "Attribute"
                              ? "bg-secondary text-muted-foreground"
                              : "bg-accent text-accent-foreground",
                          )}
                        >
                          {c.role}
                        </span>
                      </td>
                      <td className="px-4 py-2 font-mono text-xs">{c.column}</td>
                      <td className="px-4 py-2 font-mono text-xs text-muted-foreground">{c.sample}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section>
            <h3 className="mb-2 font-mono text-[11px] uppercase tracking-widest text-muted-foreground">
              Validation
            </h3>
            <ul className="flex flex-col gap-1.5">
              {logProfile.validation_issues.map((issue, i) => {
                const S = severityStyle[issue.severity]
                return (
                  <li
                    key={i}
                    className="flex items-start gap-2 rounded-lg border border-border bg-card px-3 py-2 text-sm"
                  >
                    <S.icon className={cn("mt-0.5 size-4 shrink-0", S.cls)} aria-hidden />
                    <span className="text-pretty leading-relaxed">{issue.message}</span>
                  </li>
                )
              })}
            </ul>
          </section>

          <div className="flex items-center justify-between gap-4 rounded-xl border border-border bg-secondary/60 px-4 py-3">
            <p className="flex items-center gap-2 text-xs text-muted-foreground">
              <ShieldCheck className="size-4 text-ok" aria-hidden />
              Analysis runs locally. Follow-up actions are simulation-only.
            </p>
            <button
              type="button"
              onClick={() => setImported(true)}
              className="inline-flex shrink-0 items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground transition-colors hover:opacity-90"
            >
              Analyze with agent
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
