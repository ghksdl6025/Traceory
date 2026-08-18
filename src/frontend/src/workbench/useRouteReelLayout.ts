import {
  useEffect,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
  type PointerEvent as ReactPointerEvent,
} from "react";
import type { ProcessMapDetail } from "../adapters/processMapAdapter";
import type { ReelView } from "./AdvancedMapReelBody";

export type ReelPreferences = {
  logId: string | null;
  view: ReelView;
  height: number;
  collapsed: boolean;
  heightCustomized: boolean;
  metric: "frequency" | "performance";
  visibleRoutes: number;
  mapDetail: ProcessMapDetail;
};

export const DEFAULT_REEL_HEIGHT = 160;
export const COLLAPSED_REEL_HEIGHT = 44;
export const MIN_REEL_HEIGHT = 96;
export const MAX_REEL_HEIGHT = 280;

export function useRouteReelLayout(logId: string | null, metric: "frequency" | "performance") {
  const [topVariantPaths, setTopVariantPaths] = useState(5);
  const [preferences, setPreferences] = useState<ReelPreferences>(defaultPreferences(null));
  const [isFullscreen, setIsFullscreen] = useState(false);
  const shellRef = useRef<HTMLDivElement | null>(null);
  const bodyRef = useRef<HTMLDivElement | null>(null);
  const resizeRef = useRef<{ pointerId: number; startY: number; startHeight: number } | null>(null);
  const view = preferences.view;
  const viewMinimumHeight = window.innerHeight < 620
    ? 144
    : view === "statistics"
      ? 220
      : view === "replay"
        ? 200
        : DEFAULT_REEL_HEIGHT;
  const height = preferences.collapsed
    ? COLLAPSED_REEL_HEIGHT
    : preferences.heightCustomized
      ? preferences.height
      : Math.max(preferences.height, viewMinimumHeight);

  useEffect(() => {
    if (!logId || preferences.logId !== logId) return;
    try {
      window.localStorage.setItem(preferenceKey(logId), JSON.stringify({
        view: preferences.view,
        height: preferences.height,
        collapsed: preferences.collapsed,
        heightCustomized: preferences.heightCustomized,
        metric,
        visibleRoutes: topVariantPaths,
        mapDetail: preferences.mapDetail,
      }));
    } catch {
      // Local convenience state must never block analysis.
    }
  }, [logId, metric, preferences, topVariantPaths]);

  useEffect(() => {
    const syncFullscreen = () => setIsFullscreen(document.fullscreenElement === shellRef.current);
    document.addEventListener("fullscreenchange", syncFullscreen);
    return () => document.removeEventListener("fullscreenchange", syncFullscreen);
  }, []);

  useEffect(() => {
    if (preferences.heightCustomized) return;
    const syncDefaultHeight = () => {
      setPreferences((current) => current.heightCustomized
        ? current
        : { ...current, height: defaultReelHeight() });
    };
    syncDefaultHeight();
    window.addEventListener("resize", syncDefaultHeight);
    return () => window.removeEventListener("resize", syncDefaultHeight);
  }, [preferences.heightCustomized]);

  useEffect(() => {
    bodyRef.current?.scrollTo({ top: 0, left: 0 });
  }, [view]);

  function toggleCollapsed() {
    setPreferences((current) => ({ ...current, collapsed: !current.collapsed }));
  }

  function setHeight(nextHeight: number) {
    setPreferences((current) => ({
      ...current,
      collapsed: false,
      height: clamp(nextHeight, MIN_REEL_HEIGHT, MAX_REEL_HEIGHT),
      heightCustomized: true,
    }));
  }

  function startResize(event: ReactPointerEvent<HTMLDivElement>) {
    if (event.button !== 0) return;
    resizeRef.current = {
      pointerId: event.pointerId,
      startY: event.clientY,
      startHeight: preferences.collapsed ? DEFAULT_REEL_HEIGHT : preferences.height,
    };
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function continueResize(event: ReactPointerEvent<HTMLDivElement>) {
    const resize = resizeRef.current;
    if (!resize || resize.pointerId !== event.pointerId) return;
    setHeight(resize.startHeight + (resize.startY - event.clientY));
  }

  function stopResize(event: ReactPointerEvent<HTMLDivElement>) {
    if (resizeRef.current?.pointerId !== event.pointerId) return;
    resizeRef.current = null;
    event.currentTarget.releasePointerCapture(event.pointerId);
  }

  function resizeWithKeyboard(event: ReactKeyboardEvent<HTMLDivElement>) {
    const step = event.shiftKey ? 40 : 16;
    if (event.key === "ArrowUp") {
      event.preventDefault();
      setHeight((preferences.collapsed ? DEFAULT_REEL_HEIGHT : preferences.height) + step);
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      setHeight((preferences.collapsed ? DEFAULT_REEL_HEIGHT : preferences.height) - step);
    } else if (event.key === "Home") {
      event.preventDefault();
      setHeight(MIN_REEL_HEIGHT);
    } else if (event.key === "End") {
      event.preventDefault();
      setHeight(MAX_REEL_HEIGHT);
    }
  }

  async function toggleFullscreen() {
    const shell = shellRef.current;
    if (!shell || !document.fullscreenEnabled) return;
    try {
      if (document.fullscreenElement === shell) await document.exitFullscreen();
      else await shell.requestFullscreen();
    } catch {
      // The browser may deny full screen; the workspace remains usable in place.
    }
  }

  return {
    topVariantPaths,
    setTopVariantPaths,
    preferences,
    setPreferences,
    view,
    height,
    isFullscreen,
    shellRef,
    bodyRef,
    toggleCollapsed,
    startResize,
    continueResize,
    stopResize,
    resizeWithKeyboard,
    toggleFullscreen,
  };
}

export function readReelView(value: string | null): ReelView | null {
  return value === "routes" || value === "replay" || value === "statistics" || value === "items" ? value : null;
}

export function readReelPreferences(logId: string | null): ReelPreferences {
  const fallback = defaultPreferences(logId);
  if (!logId) return fallback;
  try {
    const saved = JSON.parse(window.localStorage.getItem(preferenceKey(logId)) ?? "null") as Partial<ReelPreferences> | null;
    const view = saved?.view;
    return {
      logId,
      view: view === "routes" || view === "replay" || view === "statistics" || view === "items" ? view : fallback.view,
      height: saved?.heightCustomized
        ? clamp(Number(saved.height) || fallback.height, MIN_REEL_HEIGHT, MAX_REEL_HEIGHT)
        : defaultReelHeight(),
      collapsed: Boolean(saved?.collapsed),
      heightCustomized: Boolean(saved?.heightCustomized),
      metric: saved?.metric === "performance" ? "performance" : "frequency",
      visibleRoutes: clamp(Number(saved?.visibleRoutes) || fallback.visibleRoutes, 1, 50),
      mapDetail: saved?.mapDetail === "complete" ? "complete" : "readable",
    };
  } catch {
    return fallback;
  }
}

function defaultPreferences(logId: string | null): ReelPreferences {
  return {
    logId,
    view: "routes",
    height: DEFAULT_REEL_HEIGHT,
    collapsed: false,
    heightCustomized: false,
    metric: "frequency",
    visibleRoutes: 5,
    mapDetail: "readable",
  };
}

function preferenceKey(logId: string): string {
  return `traceory:route-reel:${logId}`;
}

function clamp(value: number, minimum: number, maximum: number): number {
  return Math.min(maximum, Math.max(minimum, value));
}

function defaultReelHeight(): number {
  if (window.innerHeight < 620) {
    return clamp(Math.round(window.innerHeight * 0.28), MIN_REEL_HEIGHT, 144);
  }
  return clamp(Math.round(window.innerHeight * 0.22), DEFAULT_REEL_HEIGHT, 240);
}
