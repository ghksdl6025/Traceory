"use client"

import { AgentInspector } from "@/components/workbench/agent-inspector"
import { ProcessMap } from "@/components/workbench/process-map"

export function MapScreen() {
  return (
    <div className="grid h-full min-h-0 gap-3 p-3 xl:grid-cols-[minmax(0,1fr)_360px]">
      <div className="min-h-0">
        <ProcessMap />
      </div>
      <div className="min-h-0">
        <AgentInspector />
      </div>
    </div>
  )
}
