import { useEffect, useState } from "react";
import { ProcessStoryShell } from "./features/process-story/ProcessStoryShell";
import { WorkbenchApp } from "./workbench/WorkbenchApp";
import { WorkbenchProvider } from "./workbench/WorkbenchProvider";

function isWorkbenchExperience(): boolean {
  return new URLSearchParams(window.location.search).get("experience") === "workbench";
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
