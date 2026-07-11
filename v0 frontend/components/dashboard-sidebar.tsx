"use client"

import { useState } from "react"
import {
  Activity,
  GitBranch,
  LayoutDashboard,
  Network,
  ScrollText,
  Settings,
  ShieldCheck,
  Waypoints,
} from "lucide-react"
import { cn } from "@/lib/utils"

const nav = [
  { label: "Overview", icon: LayoutDashboard },
  { label: "Process map", icon: Network, active: true },
  { label: "Variants", icon: GitBranch },
  { label: "Conformance", icon: ShieldCheck },
  { label: "Runs", icon: ScrollText },
  { label: "Live monitor", icon: Activity },
]

export function DashboardSidebar() {
  const [active, setActive] = useState("Process map")

  return (
    <aside className="hidden w-60 shrink-0 flex-col border-r border-sidebar-border bg-sidebar px-3 py-5 lg:flex">
      <div className="flex items-center gap-2.5 px-2">
        <div className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
          <Waypoints className="size-4" />
        </div>
        <div className="leading-tight">
          <p className="text-sm font-semibold tracking-tight">Flowtrace</p>
          <p className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
            agent mining
          </p>
        </div>
      </div>

      <nav className="mt-8 flex flex-col gap-1">
        <p className="px-3 pb-2 font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
          Analyze
        </p>
        {nav.map((item) => {
          const Icon = item.icon
          const isActive = active === item.label
          return (
            <button
              key={item.label}
              type="button"
              onClick={() => setActive(item.label)}
              aria-current={isActive ? "page" : undefined}
              className={cn(
                "flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors",
                isActive
                  ? "bg-sidebar-accent font-medium text-sidebar-accent-foreground"
                  : "text-muted-foreground hover:bg-sidebar-accent/60 hover:text-foreground",
              )}
            >
              <Icon className="size-4" />
              {item.label}
            </button>
          )
        })}
      </nav>

      <div className="mt-auto flex flex-col gap-1">
        <button
          type="button"
          className="flex items-center gap-3 rounded-md px-3 py-2 text-sm text-muted-foreground transition-colors hover:bg-sidebar-accent/60 hover:text-foreground"
        >
          <Settings className="size-4" />
          Settings
        </button>

        <div className="mt-3 flex items-center gap-3 rounded-lg border border-sidebar-border bg-card px-3 py-2.5">
          <div className="flex size-8 items-center justify-center rounded-full bg-accent text-xs font-semibold text-accent-foreground">
            AM
          </div>
          <div className="min-w-0 leading-tight">
            <p className="truncate text-xs font-medium">Ava Morgan</p>
            <p className="truncate font-mono text-[10px] text-muted-foreground">ops workspace</p>
          </div>
        </div>
      </div>
    </aside>
  )
}
