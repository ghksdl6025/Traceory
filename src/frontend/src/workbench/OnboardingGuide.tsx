import { useState } from "react";
import { Bot, Database, ShieldCheck, Sparkles } from "lucide-react";

export function OnboardingGuide({
  aiConfigured,
  model,
  onFinish,
  onOpenSettings,
}: {
  aiConfigured?: boolean;
  model?: string;
  onFinish: () => void;
  onOpenSettings: () => void;
}) {
  const [step, setStep] = useState(0);

  return (
    <div className="onboarding-backdrop">
      <section aria-labelledby="onboarding-title" aria-modal="true" className="onboarding-dialog" role="dialog">
        <header className="onboarding-header">
          <span>Step {step + 1} of 3</span>
          <button className="ghost" onClick={onFinish} type="button">Skip</button>
        </header>
        <div className="onboarding-progress" aria-hidden="true">
          {[0, 1, 2].map((index) => <span className={index <= step ? "active" : ""} key={index} />)}
        </div>

        {step === 0 && (
          <div className="onboarding-content">
            <div className="onboarding-icon"><Database /></div>
            <p className="eyebrow">Welcome</p>
            <h2 id="onboarding-title">Understand your process from an event log</h2>
            <p>Import a CSV or XLSX event log to explore its process map, statistics, variants, and cases in one local workspace.</p>
            <div className="onboarding-note">
              <ShieldCheck />
              Your uploaded logs and settings stay on this computer.
            </div>
          </div>
        )}

        {step === 1 && (
          <div className="onboarding-content">
            <div className="onboarding-icon"><Bot /></div>
            <p className="eyebrow">AI setup</p>
            <h2 id="onboarding-title">AI is optional for basic analysis</h2>
            <p>Import, process maps, statistics, variants, and cases work without an API key.</p>
            <p className="muted">An OpenAI key is only needed for Agent answers, web evidence, and AI suggestions.</p>
            <div className={aiConfigured === true ? "onboarding-status ready" : "onboarding-status optional"}>
              {aiConfigured === undefined
                ? "Checking AI settings..."
                : aiConfigured
                  ? "AI ready: " + (model ?? "configured")
                  : "No API key yet. You can configure it later in Settings."}
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="onboarding-content">
            <div className="onboarding-icon"><Sparkles /></div>
            <p className="eyebrow">First analysis</p>
            <h2 id="onboarding-title">Build your first process view</h2>
            <ol className="onboarding-steps">
              <li><strong>Import an event log</strong><span>Select or drop a CSV or XLSX file.</span></li>
              <li><strong>Confirm columns</strong><span>Choose case ID, activity, and timestamp.</span></li>
              <li><strong>Explore</strong><span>Open the map and ask the Agent when ready.</span></li>
            </ol>
          </div>
        )}

        <footer className="onboarding-actions">
          {step > 0 && <button className="ghost" onClick={() => setStep(step - 1)} type="button">Back</button>}
          {step === 1 && aiConfigured === false && (
            <button className="ghost" onClick={onOpenSettings} type="button">Configure AI</button>
          )}
          <button onClick={() => step < 2 ? setStep(step + 1) : onFinish()} type="button">
            {step === 0 ? "Get started" : step === 1 ? "Continue" : "Import a log"}
          </button>
        </footer>
      </section>
    </div>
  );
}
