import { Calendar, ChevronDown, Filter, Search, Waypoints } from "lucide-react"

export function DashboardHeader() {
  return (
    <header className="sticky top-0 z-10 border-b border-border bg-background/80 backdrop-blur">
      <div className="flex flex-wrap items-center gap-3 px-4 py-3 lg:px-6">
        <div className="flex items-center gap-2 lg:hidden">
          <div className="flex size-7 items-center justify-center rounded-lg bg-primary text-primary-foreground">
            <Waypoints className="size-4" />
          </div>
          <span className="text-sm font-semibold">Flowtrace</span>
        </div>

        <div className="min-w-0">
          <h1 className="text-lg font-semibold tracking-tight">Process map</h1>
          <p className="hidden text-xs text-muted-foreground sm:block">
            Customer support agent · 4,820 runs analyzed
          </p>
        </div>

        <div className="ml-auto flex items-center gap-2">
          <div className="hidden items-center gap-2 rounded-lg border border-border bg-card px-2.5 py-1.5 text-xs text-muted-foreground md:flex">
            <Search className="size-3.5" />
            <span>Search activities</span>
          </div>

          <button
            type="button"
            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-card px-2.5 py-1.5 text-xs font-medium transition-colors hover:bg-muted"
          >
            <Calendar className="size-3.5" />
            <span className="hidden sm:inline">Last 30 days</span>
            <ChevronDown className="size-3.5 text-muted-foreground" />
          </button>

          <button
            type="button"
            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-card px-2.5 py-1.5 text-xs font-medium transition-colors hover:bg-muted"
          >
            <Filter className="size-3.5" />
            <span className="hidden sm:inline">Filters</span>
            <span className="flex size-4 items-center justify-center rounded-full bg-accent text-[10px] font-semibold text-accent-foreground">
              2
            </span>
          </button>
        </div>
      </div>
    </header>
  )
}
