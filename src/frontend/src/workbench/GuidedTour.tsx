import { useEffect, useRef, useState, type CSSProperties } from "react";
import { MousePointer2, X } from "lucide-react";
import { tr } from "../locale";
import { navigateInApp } from "../navigation/appNavigation";

export type GuidedTourStep = {
  title: string;
  body: string;
  selector?: string;
};

const TOUR_KEY_PREFIX = "traceory:guided-tour:v3:";
const WALKTHROUGH_KEY = "traceory:interactive-walkthrough";
const WALKTHROUGH_START_KEY = "traceory:interactive-walkthrough-start";
const WALKTHROUGH_EVENT = "traceory:start-interactive-walkthrough";

const walkthroughSteps = [
  { selector: '[data-tour="sample-data"]', title: "Start with an example", titleDe: "Mit einem Beispiel starten", body: "Tap the blue button. Traceory will open a small order process for you.", bodyDe: "Tippen Sie auf die blaue Schaltfläche. Traceory öffnet einen kleinen Bestellprozess." },
  { selector: '[data-tour="continue-story"]', title: "See how the work moves", titleDe: "Arbeitsablauf ansehen", body: "Tap this button to open the process.", bodyDe: "Tippen Sie hier, um den Ablauf zu öffnen." },
  { selector: '[data-tour="primary-finding"]', title: "Open the first problem", titleDe: "Das erste Problem öffnen", body: "Tap the highlighted card. The matching path will turn orange.", bodyDe: "Tippen Sie auf die markierte Karte. Der passende Pfad wird orange." },
  { selector: '[data-tour="affected-items"]', title: "See the work behind it", titleDe: "Die betroffenen Vorgänge ansehen", body: "Open the list of items where this happened.", bodyDe: "Öffnen Sie die Liste der Vorgänge, bei denen dies passiert ist." },
  { selector: '[data-tour="affected-case"]', title: "Pick one real item", titleDe: "Einen echten Vorgang auswählen", body: "Tap one item to see what happened and when.", bodyDe: "Tippen Sie auf einen Vorgang, um zu sehen, was wann passiert ist." },
  { selector: '[data-tour="case-detail"]', title: "You found the proof", titleDe: "Sie haben den Nachweis gefunden", body: "This list shows the real steps and times. You can stay here or go back to the process.", bodyDe: "Diese Liste zeigt die echten Schritte und Zeiten. Sie können hierbleiben oder zum Prozess zurückkehren.", complete: true },
] as const;

export function startInteractiveWalkthrough(startAt = 0) {
  window.sessionStorage.setItem(WALKTHROUGH_KEY, String(startAt));
  window.sessionStorage.setItem(WALKTHROUGH_START_KEY, String(startAt));
  window.dispatchEvent(new CustomEvent(WALKTHROUGH_EVENT, { detail: startAt }));
}


export function GuidedTour({
  autoOpen = false,
  enabled = true,
  onTry,
  replayToken = 0,
  steps,
  tourId,
}: {
  autoOpen?: boolean;
  enabled?: boolean;
  onTry?: () => void;
  replayToken?: number;
  steps: GuidedTourStep[];
  tourId: string;
}) {
  const [open, setOpen] = useState(false);
  const [stepIndex, setStepIndex] = useState(0);
  const [targetRect, setTargetRect] = useState<DOMRect | null>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const dialogRef = useRef<HTMLElement>(null);
  const openerRef = useRef<HTMLElement | null>(null);
  const step = steps[stepIndex];

  useEffect(() => {
    setOpen(false);
    setStepIndex(0);
    if (!enabled || !steps.length) return;
    if (window.sessionStorage.getItem(WALKTHROUGH_KEY) !== null) return;
    if (!replayToken && (!autoOpen || window.localStorage.getItem(`${TOUR_KEY_PREFIX}${tourId}`) === "complete")) return;
    openerRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const timer = window.setTimeout(() => setOpen(true), 350);
    return () => window.clearTimeout(timer);
  }, [autoOpen, enabled, replayToken, steps.length, tourId]);

  useEffect(() => {
    const closeForWalkthrough = () => setOpen(false);
    window.addEventListener(WALKTHROUGH_EVENT, closeForWalkthrough);
    return () => window.removeEventListener(WALKTHROUGH_EVENT, closeForWalkthrough);
  }, []);

  useEffect(() => {
    if (open) closeRef.current?.focus();
  }, [open, stepIndex]);

  useEffect(() => {
    if (!open || !step?.selector) {
      setTargetRect(null);
      return;
    }
    const target = document.querySelector<HTMLElement>(step.selector);
    if (!target) {
      setTargetRect(null);
      return;
    }
    const sync = () => setTargetRect(target.getBoundingClientRect());
    target.scrollIntoView({ block: "nearest", inline: "nearest" });
    const observer = new ResizeObserver(sync);
    observer.observe(target);
    window.addEventListener("resize", sync);
    window.addEventListener("scroll", sync, true);
    sync();
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", sync);
      window.removeEventListener("scroll", sync, true);
    };
  }, [open, step?.selector]);

  useEffect(() => {
    if (!open) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") finish();
      if (event.key === "ArrowRight") next();
      if (event.key === "ArrowLeft" && stepIndex > 0) setStepIndex((value) => value - 1);
      if (event.key === "Tab") {
        const controls = Array.from(dialogRef.current?.querySelectorAll<HTMLElement>('button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])') ?? []);
        if (!controls.length) return;
        const first = controls[0];
        const last = controls[controls.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  });

  function finish() {
    window.localStorage.setItem(`${TOUR_KEY_PREFIX}${tourId}`, "complete");
    setOpen(false);
    setTargetRect(null);
    requestAnimationFrame(() => openerRef.current?.isConnected && openerRef.current.focus());
  }

  function next() {
    if (stepIndex === steps.length - 1) {
      finish();
      onTry?.();
    }
    else setStepIndex((value) => value + 1);
  }

  if (!open || !step) return null;
  const below = Boolean(targetRect && targetRect.bottom + 280 < window.innerHeight);
  const contextualStyle: CSSProperties | undefined = targetRect ? {
    left: Math.min(Math.max(16, targetRect.left), window.innerWidth - 392),
    top: below ? targetRect.bottom + 18 : Math.max(16, targetRect.top - 270),
  } : undefined;
  return (
    <div className={`guided-tour-backdrop${targetRect ? " is-contextual" : ""}`}>
      {targetRect && <>
        <div className="guided-tour-blocker" style={{ height: Math.max(0, targetRect.top), left: 0, top: 0, width: "100vw" }} />
        <div className="guided-tour-blocker" style={{ height: Math.max(0, window.innerHeight - targetRect.bottom), left: 0, top: targetRect.bottom, width: "100vw" }} />
        <div className="guided-tour-blocker" style={{ height: targetRect.height, left: 0, top: targetRect.top, width: Math.max(0, targetRect.left) }} />
        <div className="guided-tour-blocker" style={{ height: targetRect.height, left: targetRect.right, top: targetRect.top, width: Math.max(0, window.innerWidth - targetRect.right) }} />
        <div className="guided-tour-highlight" style={{ height: targetRect.height + 12, left: targetRect.left - 6, top: targetRect.top - 6, width: targetRect.width + 12 }} />
        <div className="guided-tour-target-guard" style={{ height: targetRect.height, left: targetRect.left, top: targetRect.top, width: targetRect.width }} />
      </>}
      <section
        aria-label={tr("Page guide", "Seitenanleitung")}
        aria-modal="true"
        className={`guided-tour${targetRect ? ` contextual ${below ? "below" : "above"}` : ""}`}
        ref={dialogRef}
        role="dialog"
        style={contextualStyle}
      >
        <header>
          <span className="guided-tour-icon" aria-hidden="true"><MousePointer2 size={20} /></span>
          <span>{tr(`Step ${stepIndex + 1} of ${steps.length}`, `Schritt ${stepIndex + 1} von ${steps.length}`)}</span>
          <button aria-label={tr("Close guide", "Anleitung schließen")} className="guided-tour-close" onClick={finish} ref={closeRef} type="button"><X size={19} /></button>
        </header>
        <div className="guided-tour-progress" aria-hidden="true">
          {steps.map((_, index) => <span className={index <= stepIndex ? "active" : ""} key={index} />)}
        </div>
        <div className="guided-tour-copy">
          <h2>{step.title}</h2>
          <p>{step.body}</p>
        </div>
        <footer>
          <button className="text-button" onClick={finish} type="button">{tr("Skip", "Überspringen")}</button>
          <div>
            {stepIndex > 0 && <button className="ghost" onClick={() => setStepIndex((value) => value - 1)} type="button">{tr("Back", "Zurück")}</button>}
            <button onClick={next} type="button">{stepIndex === steps.length - 1 ? onTry ? tr("Try it", "Ausprobieren") : tr("Done", "Fertig") : tr("Next", "Weiter")}</button>
          </div>
        </footer>
      </section>
    </div>
  );
}

export function InteractiveWalkthrough() {
  const [stepIndex, setStepIndex] = useState(() => Number(window.sessionStorage.getItem(WALKTHROUGH_KEY) ?? -1));
  const [startIndex, setStartIndex] = useState(() => Number(window.sessionStorage.getItem(WALKTHROUGH_START_KEY) ?? 0));
  const [rect, setRect] = useState<DOMRect | null>(null);
  const step = walkthroughSteps[stepIndex];

  useEffect(() => {
    document.documentElement.classList.toggle("interactive-walkthrough-active", Boolean(step));
    return () => document.documentElement.classList.remove("interactive-walkthrough-active");
  }, [step]);

  useEffect(() => {
    const start = (event: Event) => {
      const next = (event as CustomEvent<number>).detail ?? 0;
      setStartIndex(next);
      setStepIndex(next);
    };
    window.addEventListener(WALKTHROUGH_EVENT, start);
    return () => window.removeEventListener(WALKTHROUGH_EVENT, start);
  }, []);

  useEffect(() => {
    if (!step) return;
    let target: HTMLElement | null = null;
    let scrollTarget: HTMLElement | null = null;
    const advance = () => {
      const next = stepIndex + 1;
      window.sessionStorage.setItem(WALKTHROUGH_KEY, String(next));
      setStepIndex(next);
    };
    const handleClick = (event: MouseEvent) => {
      if (!("complete" in step && step.complete) && (event.target as Element).closest(step.selector)) advance();
    };
    const sync = () => {
      const nextTarget = document.querySelector<HTMLElement>(step.selector);
      if (!nextTarget) {
        const nextStep = walkthroughSteps.findIndex((candidate, index) => index > stepIndex && document.querySelector(candidate.selector));
        if (nextStep > stepIndex) {
          window.sessionStorage.setItem(WALKTHROUGH_KEY, String(nextStep));
          setStepIndex(nextStep);
          return;
        }
      }
      if (nextTarget !== target) {
        scrollTarget?.classList.remove("interactive-walkthrough-scroll-target");
        target = nextTarget;
        scrollTarget = target?.closest<HTMLElement>("section, article") ?? target;
        scrollTarget?.classList.add("interactive-walkthrough-scroll-target");
        scrollTarget?.scrollIntoView({ behavior: "smooth", block: "start" });
      }
      setRect(target?.getBoundingClientRect() ?? null);
    };
    const observer = new MutationObserver(sync);
    observer.observe(document.body, { childList: true, subtree: true });
    document.addEventListener("click", handleClick, true);
    window.addEventListener("resize", sync);
    window.addEventListener("scroll", sync, true);
    sync();
    return () => {
      scrollTarget?.classList.remove("interactive-walkthrough-scroll-target");
      observer.disconnect();
      document.removeEventListener("click", handleClick, true);
      window.removeEventListener("resize", sync);
      window.removeEventListener("scroll", sync, true);
    };
  }, [step, stepIndex]);

  function finish() {
    window.sessionStorage.removeItem(WALKTHROUGH_KEY);
    window.sessionStorage.removeItem(WALKTHROUGH_START_KEY);
    setStepIndex(-1);
    setRect(null);
  }

  function returnToProcess() {
    const params = new URLSearchParams(window.location.search);
    const logId = params.get("log_id");
    const findingId = params.get("finding");
    if (!logId) return finish();
    const target = new URLSearchParams({ log_id: logId, screen: "process" });
    if (findingId) target.set("finding", findingId);
    window.sessionStorage.removeItem(WALKTHROUGH_KEY);
    window.sessionStorage.removeItem(WALKTHROUGH_START_KEY);
    navigateInApp(`/?${target.toString()}`);
  }

  if (!step) return null;
  const below = Boolean(rect && rect.bottom + 190 < window.innerHeight);
  const bubbleStyle: CSSProperties | undefined = rect ? {
    left: Math.min(Math.max(16, rect.left), window.innerWidth - 336),
    top: below ? rect.bottom + 18 : Math.max(16, rect.top - 174),
  } : undefined;
  return (
    <>
      {rect && <>
        <div className="interactive-walkthrough-blocker" style={{ height: Math.max(0, rect.top), left: 0, top: 0, width: "100vw" }} />
        <div className="interactive-walkthrough-blocker" style={{ height: Math.max(0, window.innerHeight - rect.bottom), left: 0, top: rect.bottom, width: "100vw" }} />
        <div className="interactive-walkthrough-blocker" style={{ height: rect.height, left: 0, top: rect.top, width: Math.max(0, rect.left) }} />
        <div className="interactive-walkthrough-blocker" style={{ height: rect.height, left: rect.right, top: rect.top, width: Math.max(0, window.innerWidth - rect.right) }} />
      </>}
      {rect && <div className="interactive-walkthrough-highlight" style={{ height: rect.height + 12, left: rect.left - 6, top: rect.top - 6, width: rect.width + 12 }} />}
      <aside className={`interactive-walkthrough-bubble ${below ? "below" : "above"}${rect ? "" : " waiting"}`} style={bubbleStyle}>
        <span>{"complete" in step && step.complete
          ? tr("Finished", "Fertig")
          : tr(`Action ${stepIndex - startIndex + 1} of ${walkthroughSteps.length - startIndex - 1}`, `Aktion ${stepIndex - startIndex + 1} von ${walkthroughSteps.length - startIndex - 1}`)}</span>
        <strong>{tr(step.title, step.titleDe)}</strong>
        <p>{tr(step.body, step.bodyDe)}</p>
        <div>
          <button className="text-button" onClick={finish} type="button">{"complete" in step && step.complete ? tr("Stay here", "Hierbleiben") : tr("Exit guide", "Anleitung beenden")}</button>
          {"complete" in step && step.complete && <button onClick={returnToProcess} type="button">{tr("Back to process", "Zurück zum Prozess")}</button>}
        </div>
      </aside>
    </>
  );
}
