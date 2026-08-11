import { useEffect, useState } from "react";
import { ProcessStoryShell } from "./features/process-story/ProcessStoryShell";
import { WorkbenchApp } from "./workbench/WorkbenchApp";
import { InteractiveWalkthrough } from "./workbench/GuidedTour";
import { WorkbenchProvider } from "./workbench/WorkbenchProvider";
import { readLastOpenedLogId } from "./navigation/recentAnalysis";
import { isStoryScreen, normalizeAppLocation, replaceWithNormalizedLocation } from "./navigation/appNavigation";

function shouldShowWorkbench(): boolean {
  const params = normalizeAppLocation();
  replaceWithNormalizedLocation(params);
  const screen = params.get("screen");
  if (screen) return !isStoryScreen(screen) || (!params.get("journey") && !params.get("log_id"));
  const lastLogId = readLastOpenedLogId();
  if (!lastLogId) return true;
  params.set("log_id", lastLogId);
  params.set("screen", "home");
  window.history.replaceState(null, "", `${window.location.pathname}?${params.toString()}`);
  return false;
}

export default function App() {
  const [showWorkbench, setShowWorkbench] = useState(shouldShowWorkbench);

  useEffect(() => {
    const syncScreen = () => setShowWorkbench(shouldShowWorkbench());
    window.addEventListener("popstate", syncScreen);
    return () => window.removeEventListener("popstate", syncScreen);
  }, []);

  return (
    <>
      {showWorkbench ? (
        <WorkbenchProvider>
          <WorkbenchApp />
        </WorkbenchProvider>
      ) : <ProcessStoryShell />}
      <InteractiveWalkthrough />
    </>
  );
}
