import { WorkbenchApp } from "./workbench/WorkbenchApp";
import { WorkbenchProvider } from "./workbench/WorkbenchProvider";

export default function App() {
  return (
    <WorkbenchProvider>
      <WorkbenchApp />
    </WorkbenchProvider>
  );
}
