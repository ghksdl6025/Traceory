import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import { actions as initialActions, buildAnswer, type ActionStatus, type AgentPhase, type ScreenId } from "./mockData";

type WorkbenchContextValue = {
  screen: ScreenId;
  setScreen: (screen: ScreenId) => void;
  imported: boolean;
  importLog: () => void;
  phase: AgentPhase;
  question: string;
  answer: string;
  runId: string;
  askAgent: (question: string) => void;
  actions: Array<{ id: string; title: string; status: ActionStatus }>;
  setActionStatus: (id: string, status: ActionStatus) => void;
};

const WorkbenchContext = createContext<WorkbenchContextValue | null>(null);

export function WorkbenchProvider({ children }: { children: ReactNode }) {
  const [screen, setScreen] = useState<ScreenId>("import");
  const [imported, setImported] = useState(false);
  const [phase, setPhase] = useState<AgentPhase>("idle");
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [runId, setRunId] = useState("");
  const [actions, setActions] = useState(initialActions);

  function importLog() {
    setImported(true);
    setScreen("map");
  }

  function askAgent(nextQuestion: string) {
    setQuestion(nextQuestion);
    setAnswer("");
    setRunId(`run_${Math.random().toString(36).slice(2, 8)}`);
    setScreen("agent");
    setPhase("queued");
    window.setTimeout(() => setPhase("running"), 300);
    window.setTimeout(() => {
      setAnswer(buildAnswer(nextQuestion));
      setPhase("completed");
    }, 1400);
  }

  function setActionStatus(id: string, status: ActionStatus) {
    setActions((items) => items.map((item) => item.id === id ? { ...item, status } : item));
  }

  const value = useMemo(
    () => ({ screen, setScreen, imported, importLog, phase, question, answer, runId, askAgent, actions, setActionStatus }),
    [screen, imported, phase, question, answer, runId, actions],
  );

  return <WorkbenchContext.Provider value={value}>{children}</WorkbenchContext.Provider>;
}

export function useWorkbench() {
  const value = useContext(WorkbenchContext);
  if (!value) throw new Error("useWorkbench must be used within WorkbenchProvider");
  return value;
}
