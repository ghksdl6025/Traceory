"use client"

import { Boxes, FileInput, HardDrive } from "lucide-react"
import { LOG_NAME } from "@/lib/mock-data"
import { useWorkbench, type AgentPhase } from "@/lib/workbench-context"
import { cn } from "@/lib/utils"

const phaseLabel: Record<AgentPhase, string> = {
  idle: "Agent idle",
  queued: "Agent queued",
  running: "Agent running",
  completed: "Analysis ready",
  failed: "Run failed",
}

export function AppHeader() {
  const { imported, phase, setScreen } = useWorkbench()

  return (
    <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b border-border bg-card px-4">
      <div className="flex min-w-0 items-center gap-3">
        <h1 className="whitespace-nowrap text-sm font-semibold tracking-tight">
          Agentic Process Analyst
        </h1>
        {imported && (
          <>
            <span className="h-4 w-px bg-border" aria-hidden />
            <span className="truncate font-mono text-xs text-muted-foreground">{LOG_NAME}</span>
          </>
        )}
      </div>

      <div className="flex items-center gap-2">
        <span className="hidden items-center gap-1.5 rounded-full border border-border bg-secondary px-2.5 py-1 text-[11px] font-medium text-muted-foreground sm:inline-flex">
          <HardDrive className="size-3" aria-hidden />
          Local backend
          <span className="ml-0.5 size-1.5 rounded-full bg-ok" aria-hidden />
        </span>

        <span
          className={cn(
            "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium",
            phase === "running" || phase === "queued"
              ? "border-accent-strong/30 bg-accent text-accent-foreground"
              : phase === "completed"
                ? "border-ok/30 bg-ok/10 text-ok"
                : phase === "failed"
                  ? "border-destructive/30 bg-destructive/10 text-destructive"
                  : "border-border bg-secondary text-muted-foreground",
          )}
        >
          <span
            className={cn(
              "size-1.5 rounded-full",
              phase === "running" || phase === "queued"
                ? "animate-pulse bg-accent-strong"
                : phase === "completed"
                  ? "bg-ok"
                  : phase === "failed"
                    ? "bg-destructive"
                    : "bg-muted-foreground",
            )}
            aria-hidden
          />
          {phaseLabel[phase]}
        </span>

        <div className="ml-1 flex items-center gap-1">
          <button
            type="button"
            onClick={() => setScreen("import")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-card px-2.5 py-1.5 text-xs font-medium text-foreground transition-colors hover:bg-secondary"
          >
            <FileInput className="size-3.5" aria-hidden />
            <span className="hidden md:inline">Import log</span>
          </button>
          <button
            type="button"
            disabled={!imported}
            onClick={() => setScreen("artifacts")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-card px-2.5 py-1.5 text-xs font-medium text-foreground transition-colors hover:bg-secondary disabled:cursor-not-allowed disabled:opacity-40"
          >
            <Boxes className="size-3.5" aria-hidden />
            <span className="hidden md:inline">Artifacts</span>
          </button>
        </div>
      </div>
    </header>
  )
}
