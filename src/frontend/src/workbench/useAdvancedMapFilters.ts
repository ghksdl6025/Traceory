import { useEffect, useRef, useState } from "react";
import type { CaseFilterContext } from "../types/api";
import { tr } from "../locale";
import { sameCaseFilter, writeCaseFilterToUrl } from "./caseFilterUrl";
import { updateExploreUrl } from "./exploreUrl";

export function useAdvancedMapFilters(
  context: CaseFilterContext,
  status: "idle" | "loading" | "loaded" | "error",
  applyContext: (context: CaseFilterContext) => Promise<void>,
) {
  const [open, setOpen] = useState(false);
  const [undoCount, setUndoCount] = useState(0);
  const [undoMessage, setUndoMessage] = useState("");
  const buttonRef = useRef<HTMLButtonElement | null>(null);
  const closeButtonRef = useRef<HTMLButtonElement | null>(null);
  const lastTriggerRef = useRef<HTMLElement | null>(null);
  const undoRef = useRef<CaseFilterContext[]>([]);

  function openDrawer(trigger?: HTMLElement | null) {
    lastTriggerRef.current = trigger
      ?? (document.activeElement instanceof HTMLElement ? document.activeElement : buttonRef.current);
    setOpen(true);
  }

  function closeDrawer() {
    const trigger = lastTriggerRef.current;
    setOpen(false);
    requestAnimationFrame(() => trigger?.isConnected && trigger.focus());
  }

  async function apply(next: CaseFilterContext, recordUndo = true) {
    if (sameCaseFilter(context, next)) return;
    await applyContext(next);
    if (recordUndo) {
      undoRef.current.push(context);
      setUndoCount(undoRef.current.length);
    }
    setUndoMessage("");
    updateExploreUrl((params) => writeCaseFilterToUrl(params, next));
  }

  async function undo() {
    const previous = undoRef.current.at(-1);
    if (!previous || status === "loading") return;
    try {
      await applyContext(previous);
      undoRef.current.pop();
      setUndoCount(undoRef.current.length);
      updateExploreUrl((params) => writeCaseFilterToUrl(params, previous));
      setUndoMessage(tr("Previous filter restored", "Vorheriger Filter wiederhergestellt"));
    } catch {
      setUndoMessage(tr("Previous filter could not be restored", "Vorheriger Filter konnte nicht wiederhergestellt werden"));
    }
  }

  function resetUndo() {
    undoRef.current = [];
    setUndoCount(0);
  }

  useEffect(() => {
    if (!open) return;
    closeButtonRef.current?.focus();
  }, [open]);

  useEffect(() => {
    if (!undoMessage) return;
    const timer = window.setTimeout(() => setUndoMessage(""), 2600);
    return () => window.clearTimeout(timer);
  }, [undoMessage]);

  return {
    open,
    buttonRef,
    closeButtonRef,
    undoCount,
    undoMessage,
    canUndo: undoCount > 0,
    openDrawer,
    closeDrawer,
    apply,
    undo,
    resetUndo,
  };
}
