import { useEffect, useState } from "react";
import { ProcessStoryShell } from "./features/process-story/ProcessStoryShell";
import { WorkbenchApp } from "./workbench/WorkbenchApp";
import { WorkbenchProvider } from "./workbench/WorkbenchProvider";

function isStoryExperience(): boolean {
  return new URLSearchParams(window.location.search).get("experience") === "story";
}

export default function App() {
  const [showStoryExperience, setShowStoryExperience] = useState(isStoryExperience);

  useEffect(() => {
    const syncExperience = () => setShowStoryExperience(isStoryExperience());
    window.addEventListener("popstate", syncExperience);
    return () => window.removeEventListener("popstate", syncExperience);
  }, []);

  if (showStoryExperience) return <ProcessStoryShell />;

  return (
    <WorkbenchProvider>
      <WorkbenchApp />
    </WorkbenchProvider>
  );
}
