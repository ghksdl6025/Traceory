"use client"

import {
  Boxes,
  FileInput,
  GitBranch,
  ListChecks,
  Network,
  Sparkles,
  Table2,
} from "lucide-react"
import { cn } from "@/lib/utils"
import { useWorkbench, type ScreenId } from "@/lib/workbench-context"

const ITEMS: { id: ScreenId; label: string; icon: typeof Network }[] = [
  { id: "import", label: "Import", icon: FileInput },
  { id: "map", label: "Map", icon: Network },
  { id: "statistics", label: "Statistics", icon: Table2 },
  { id: "cases", label: "Cases", icon: GitBranch },
  { id: "agent", label: "Agent", icon: Sparkles },
  { id: "actions", label: "Actions", icon: ListChecks },
  { id: "artifacts", label: "Artifacts", icon: Boxes },
]

export function NavRail() {
  const { screen, setScreen, imported, phase, pendingActionCount } = useWorkbench()

  return (
    <nav
      aria-label="Primary"
      className="flex w-[76px] shrink-0 flex-col items-center gap-1 border-r border-border bg-sidebar py-3"
    >
      <div className="mb-3 flex size-9 items-center justify-center rounded-lg bg-primary text-primary-foreground">
        <Sparkles className="size-4" aria-hidden />
        <span className="sr-only">Agentic Process Analyst</span>
      </div>

      {ITEMS.map((item) => {
        const active = screen === item.id
        const disabled = !imported && item.id !== "import"
        const showAgentDot = item.id === "agent" && phase === "running"
        const showActionBadge = item.id === "actions" && pendingActionCount > 0
        return (
          <button
            key={item.id}
            type="button"
            disabled={disabled}
            onClick={() => setScreen(item.id)}
            aria-current={active ? "page" : undefined}
            className={cn(
              "group relative flex w-[60px] flex-col items-center gap-1 rounded-lg py-2 text-[11px] font-medium transition-colors",
              active
                ? "bg-accent text-accent-foreground"
                : "text-muted-foreground hover:bg-sidebar-accent hover:text-foreground",
              disabled && "cursor-not-allowed opacity-35 hover:bg-transparent hover:text-muted-foreground",
            )}
          >
            <span className="relative">
              <item.icon className="size-[18px]" aria-hidden />
              {showAgentDot && (
                <span className="absolute -right-1.5 -top-1 flex size-2">
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-accent-strong opacity-75" />
                  <span className="relative inline-flex size-2 rounded-full bg-accent-strong" />
                </span>
              )}
              {showActionBadge && (
                <span className="absolute -right-2 -top-1.5 flex min-w-4 items-center justify-center rounded-full bg-accent-strong px-1 text-[9px] font-semibold text-primary-foreground">
                  {pendingActionCount}
                </span>
              )}
            </span>
            {item.label}
          </button>
        )
      })}
    </nav>
  )
}
