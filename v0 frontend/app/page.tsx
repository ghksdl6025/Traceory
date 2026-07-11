import { BottleneckPanel } from "@/components/bottleneck-panel"
import { DashboardHeader } from "@/components/dashboard-header"
import { DashboardSidebar } from "@/components/dashboard-sidebar"
import { KpiCards } from "@/components/kpi-cards"
import { ProcessExplorer } from "@/components/process-explorer"
import { RecentRuns } from "@/components/recent-runs"
import { VariantList } from "@/components/variant-list"

export default function Page() {
  return (
    <div className="flex min-h-screen bg-background">
      <DashboardSidebar />

      <div className="flex min-w-0 flex-1 flex-col">
        <DashboardHeader />

        <main className="flex-1 space-y-4 px-4 py-4 lg:px-6 lg:py-6">
          <KpiCards />

          <ProcessExplorer />

          <div className="grid gap-4 xl:grid-cols-2">
            <BottleneckPanel />
            <VariantList />
          </div>

          <RecentRuns />
        </main>
      </div>
    </div>
  )
}
