import { useEffect, useState } from "react";
import { ProcessStoryShell } from "./features/process-story/ProcessStoryShell";
import { WorkbenchApp } from "./workbench/WorkbenchApp";
import { WorkbenchProvider } from "./workbench/WorkbenchProvider";

function isWorkbenchExperience(): boolean {
  const params = new URLSearchParams(window.location.search);
  return params.get("experience") !== "story" || !params.get("journey");
}

export default function App() {
  const [showWorkbenchExperience, setShowWorkbenchExperience] = useState(isWorkbenchExperience);

  useEffect(() => {
    const syncExperience = () => setShowWorkbenchExperience(isWorkbenchExperience());
    window.addEventListener("popstate", syncExperience);
    return () => window.removeEventListener("popstate", syncExperience);
  }, []);

  if (!showWorkbenchExperience) return <ProcessStoryShell />;

  return (
    <WorkbenchProvider>
      <WorkbenchApp />
    </WorkbenchProvider>
  );
}
