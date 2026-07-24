import { useState } from "react";
import { Bot, Database, ShieldCheck, Sparkles } from "lucide-react";
import { tr } from "../locale";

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
          <span>{tr(`Step ${step + 1} of 3`, `Schritt ${step + 1} von 3`)}</span>
          <button className="ghost" onClick={onFinish} type="button">{tr("Skip", "Überspringen")}</button>
        </header>
        <div className="onboarding-progress" aria-hidden="true">
          {[0, 1, 2].map((index) => <span className={index <= step ? "active" : ""} key={index} />)}
        </div>

        {step === 0 && (
          <div className="onboarding-content">
            <div className="onboarding-icon"><Database /></div>
            <p className="eyebrow">{tr("Welcome", "Willkommen")}</p>
            <h2 id="onboarding-title">{tr("Understand your process from an event log", "Verstehen Sie Ihren Prozess anhand eines Event Logs")}</h2>
            <p>{tr("Import a CSV or XLSX event log to explore its process map, statistics, variants, and cases in one local workspace.", "Importieren Sie ein CSV- oder XLSX-Event-Log und untersuchen Sie Prozesskarte, Kennzahlen, Varianten und Fälle lokal.")}</p>
            <div className="onboarding-note">
              <ShieldCheck />
              {tr("Your uploaded logs and settings stay on this computer.", "Ihre hochgeladenen Logs und Einstellungen bleiben auf diesem Computer.")}
            </div>
          </div>
        )}

        {step === 1 && (
          <div className="onboarding-content">
            <div className="onboarding-icon"><Bot /></div>
            <p className="eyebrow">{tr("AI setup", "KI-Einrichtung")}</p>
            <h2 id="onboarding-title">{tr("AI is optional for basic analysis", "KI ist für die Basisanalyse optional")}</h2>
            <p>{tr("Import, process maps, statistics, variants, and cases work without an API key.", "Import, Prozesskarten, Kennzahlen, Varianten und Fälle funktionieren ohne API-Schlüssel.")}</p>
            <p className="muted">{tr("An OpenAI key is only needed for Agent answers, web evidence, and AI suggestions.", "Ein OpenAI-Schlüssel wird nur für Agentenantworten, Webquellen und KI-Vorschläge benötigt.")}</p>
            <div className={aiConfigured === true ? "onboarding-status ready" : "onboarding-status optional"}>
              {aiConfigured === undefined
                ? tr("Checking AI settings...", "KI-Einstellungen werden geprüft...")
                : aiConfigured
                  ? tr("AI ready: ", "KI bereit: ") + (model ?? tr("configured", "konfiguriert"))
                  : tr("No API key yet. You can configure it later in Settings.", "Noch kein API-Schlüssel. Sie können ihn später in den Einstellungen hinterlegen.")}
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="onboarding-content">
            <div className="onboarding-icon"><Sparkles /></div>
            <p className="eyebrow">{tr("First analysis", "Erste Analyse")}</p>
            <h2 id="onboarding-title">{tr("Build your first process view", "Erstellen Sie Ihre erste Prozessansicht")}</h2>
            <ol className="onboarding-steps">
              <li><strong>{tr("Import an event log", "Event Log importieren")}</strong><span>{tr("Select or drop a CSV or XLSX file.", "CSV- oder XLSX-Datei auswählen oder ablegen.")}</span></li>
              <li><strong>{tr("Confirm columns", "Spalten bestätigen")}</strong><span>{tr("Choose case ID, activity, and timestamp.", "Fall-ID, Aktivität und Zeitstempel auswählen.")}</span></li>
              <li><strong>{tr("Explore", "Erkunden")}</strong><span>{tr("Open the map and ask the Agent when ready.", "Öffnen Sie die Karte und fragen Sie den Agenten.")}</span></li>
            </ol>
          </div>
        )}

        <footer className="onboarding-actions">
          {step > 0 && <button className="ghost" onClick={() => setStep(step - 1)} type="button">{tr("Back", "Zurück")}</button>}
          {step === 1 && aiConfigured === false && (
            <button className="ghost" onClick={onOpenSettings} type="button">{tr("Configure AI", "KI konfigurieren")}</button>
          )}
          <button onClick={() => step < 2 ? setStep(step + 1) : onFinish()} type="button">
            {step === 0 ? tr("Get started", "Loslegen") : step === 1 ? tr("Continue", "Weiter") : tr("Import a log", "Log importieren")}
          </button>
        </footer>
      </section>
    </div>
  );
}
