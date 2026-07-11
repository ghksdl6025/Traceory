import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react"
import { kpis } from "@/lib/mock-data"
import { cn } from "@/lib/utils"

export function KpiCards() {
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
      {kpis.map((kpi) => {
        const isGood =
          kpi.trend === "flat"
            ? true
            : kpi.trend === "up"
              ? kpi.goodWhenUp
              : !kpi.goodWhenUp
        const Icon =
          kpi.trend === "up" ? ArrowUpRight : kpi.trend === "down" ? ArrowDownRight : Minus

        return (
          <div
            key={kpi.label}
            className="flex flex-col gap-3 rounded-xl border border-border bg-card p-4"
          >
            <p className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
              {kpi.label}
            </p>
            <div className="flex items-end justify-between gap-2">
              <span className="text-2xl font-semibold tracking-tight">{kpi.value}</span>
              <span
                className={cn(
                  "flex items-center gap-0.5 rounded-full px-1.5 py-0.5 text-xs font-medium",
                  isGood
                    ? "bg-accent text-accent-foreground"
                    : "bg-[var(--warn)]/12 text-[var(--warn)]",
                )}
              >
                <Icon className="size-3" />
                {kpi.delta}
              </span>
            </div>
          </div>
        )
      })}
    </div>
  )
}
