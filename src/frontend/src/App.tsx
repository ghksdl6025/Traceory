import { useEffect, useState } from "react";
import { ProcessStoryShell } from "./features/process-story/ProcessStoryShell";
import { WorkbenchApp } from "./workbench/WorkbenchApp";
import { InteractiveWalkthrough } from "./workbench/GuidedTour";
import { WorkbenchProvider } from "./workbench/WorkbenchProvider";
import { readLastOpenedLogId } from "./navigation/recentAnalysis";

function isWorkbenchExperience(): boolean {
  const params = new URLSearchParams(window.location.search);
  const explicitExperience = params.get("experience");
  if (explicitExperience) {
    return explicitExperience !== "story" || (!params.get("journey") && !params.get("log_id"));
  }
  const lastLogId = readLastOpenedLogId();
  if (!lastLogId) return true;
  params.set("experience", "story");
  params.set("log_id", lastLogId);
  params.set("story_screen", "home");
  window.history.replaceState(null, "", `${window.location.pathname}?${params.toString()}`);
  return false;
}

export default function App() {
  const [showWorkbenchExperience, setShowWorkbenchExperience] = useState(isWorkbenchExperience);

  useEffect(() => {
    const syncExperience = () => setShowWorkbenchExperience(isWorkbenchExperience());
    window.addEventListener("popstate", syncExperience);
    return () => window.removeEventListener("popstate", syncExperience);
  }, []);

  return (
    <>
      {showWorkbenchExperience ? (
        <WorkbenchProvider>
          <WorkbenchApp />
        </WorkbenchProvider>
      ) : <ProcessStoryShell />}
      <InteractiveWalkthrough />
    </>
  );
}
