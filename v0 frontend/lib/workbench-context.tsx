"use client"

import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react"
import {
  buildReport,
  initialActions,
  type ActionProposal,
  type ActionStatus,
  type AgentReport,
} from "@/lib/mock-data"

export type ScreenId = "import" | "map" | "statistics" | "cases" | "agent" | "actions" | "artifacts"

export type Selection =
  | { kind: "none" }
  | { kind: "node"; id: string; label: string }
  | { kind: "edge"; source: string; target: string; label: string }
  | { kind: "case"; id: string; label: string }
  | { kind: "variant"; id: string; label: string }

export type AgentPhase = "idle" | "queued" | "running" | "completed" | "failed"

const RUNNING_STEPS = [
  "Collecting process evidence…",
  "Checking bottlenecks and waiting times…",
  "Scanning for rework and deviations…",
  "Preparing recommendation…",
]

type WorkbenchState = {
  screen: ScreenId
  setScreen: (s: ScreenId) => void

  imported: boolean
  setImported: (v: boolean) => void

  selection: Selection
  setSelection: (s: Selection) => void
  clearSelection: () => void

  // agent
  phase: AgentPhase
  progressStep: string
  question: string
  report: AgentReport | null
  runId: string
  askAgent: (question: string, evidenceLabel?: string) => void

  // actions
  actions: ActionProposal[]
  setActionStatus: (id: string, status: ActionStatus) => void
  pendingActionCount: number
}

const Ctx = createContext<WorkbenchState | null>(null)

export function WorkbenchProvider({ children }: { children: ReactNode }) {
  const [screen, setScreen] = useState<ScreenId>("import")
  const [imported, setImportedState] = useState(false)
  const [selection, setSelection] = useState<Selection>({ kind: "none" })

  const [phase, setPhase] = useState<AgentPhase>("idle")
  const [progressStep, setProgressStep] = useState("")
  const [question, setQuestion] = useState("")
  const [report, setReport] = useState<AgentReport | null>(null)
  const [runId, setRunId] = useState("")

  const [actions, setActions] = useState<ActionProposal[]>(initialActions)
  const timers = useRef<ReturnType<typeof setTimeout>[]>([])

  const clearSelection = useCallback(() => setSelection({ kind: "none" }), [])

  const setImported = useCallback((v: boolean) => {
    setImportedState(v)
    if (v) setScreen("map")
  }, [])

  const askAgent = useCallback((q: string, evidenceLabel?: string) => {
    // reset any pending timers
    timers.current.forEach(clearTimeout)
    timers.current = []

    setQuestion(q)
    setReport(null)
    setScreen("agent")
    setPhase("queued")
    setRunId(`run_${Math.random().toString(36).slice(2, 8)}`)
    setProgressStep("Queued…")

    timers.current.push(
      setTimeout(() => {
        setPhase("running")
        setProgressStep(RUNNING_STEPS[0])
      }, 500),
    )
    RUNNING_STEPS.forEach((step, i) => {
      timers.current.push(
        setTimeout(() => setProgressStep(step), 800 + i * 750),
      )
    })
    timers.current.push(
      setTimeout(() => {
        setReport(buildReport(q, evidenceLabel))
        setPhase("completed")
      }, 800 + RUNNING_STEPS.length * 750),
    )
  }, [])

  const setActionStatus = useCallback((id: string, status: ActionStatus) => {
    setActions((prev) => prev.map((a) => (a.action_id === id ? { ...a, status } : a)))
  }, [])

  const pendingActionCount = actions.filter((a) => a.status === "pending").length

  const value = useMemo<WorkbenchState>(
    () => ({
      screen,
      setScreen,
      imported,
      setImported,
      selection,
      setSelection,
      clearSelection,
      phase,
      progressStep,
      question,
      report,
      runId,
      askAgent,
      actions,
      setActionStatus,
      pendingActionCount,
    }),
    [screen, imported, setImported, selection, clearSelection, phase, progressStep, question, report, runId, askAgent, actions, setActionStatus, pendingActionCount],
  )

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useWorkbench() {
  const ctx = useContext(Ctx)
  if (!ctx) throw new Error("useWorkbench must be used within WorkbenchProvider")
  return ctx
}
