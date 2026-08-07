import { useEffect, useState } from "react";
import { Bot, Check, Database, ShieldCheck } from "lucide-react";
import { getAppSettings, updateAppSettings, type AppSettings } from "../api/settings";
import { tr } from "../locale";

type AiProvider = AppSettings["ai_provider"];

export function OnboardingGuide({
  onFinish,
  onSaved,
}: {
  onFinish: () => void;
  onSaved: () => Promise<void>;
}) {
  const [step, setStep] = useState(0);
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [provider, setProvider] = useState<AiProvider | null>(null);
  const [apiKey, setApiKey] = useState("");
  const [model, setModel] = useState("gpt-5-nano");
  const [status, setStatus] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    getAppSettings().then((next) => {
      setSettings(next);
      setModel(next.openai_model);
      if (next.ai_setup_complete) setProvider(next.ai_provider);
    }).catch(() => setStatus(tr("Could not load AI settings.", "KI-Einstellungen konnten nicht geladen werden.")));
  }, []);

  async function saveChoice() {
    if (!provider) {
      setStatus(tr("Choose one option to continue.", "Wählen Sie eine Option, um fortzufahren."));
      return;
    }
    if (provider === "openai" && !apiKey && !settings?.openai_api_key_configured) {
      setStatus(tr("Enter an OpenAI API key to use OpenAI.", "Geben Sie einen OpenAI-API-Schlüssel ein."));
      return;
    }
    setSaving(true);
    setStatus("");
    try {
      const next = await updateAppSettings({
        ai_provider: provider,
        ai_setup_complete: true,
        openai_api_key: provider === "openai" && apiKey ? apiKey : undefined,
        openai_model: model,
      });
      setSettings(next);
      setApiKey("");
      await onSaved();
      setStep(1);
    } catch {
      setStatus(tr("Could not save AI settings.", "KI-Einstellungen konnten nicht gespeichert werden."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="onboarding-backdrop">
      <section aria-labelledby="onboarding-title" aria-modal="true" className="onboarding-dialog" role="dialog">
        <header className="onboarding-header">
          <span>{tr(`Step ${step + 1} of 2`, `Schritt ${step + 1} von 2`)}</span>
        </header>
        <div className="onboarding-progress" aria-hidden="true">
          {[0, 1].map((index) => <span className={index <= step ? "active" : ""} key={index} />)}
        </div>

        {step === 0 ? (
          <div className="onboarding-content">
            <div className="onboarding-icon"><Bot /></div>
            <p className="eyebrow">{tr("AI setup", "KI-Einrichtung")}</p>
            <h2 id="onboarding-title">{tr("Would you like to use AI?", "Möchten Sie KI verwenden?")}</h2>
            <p>{tr("Process maps, findings, cases, and evidence work without AI. You can change this later in Settings.", "Prozesskarten, Befunde, Fälle und Nachweise funktionieren ohne KI. Sie können dies später ändern.")}</p>
            <fieldset className="ai-provider-options">
              <legend className="sr-only">{tr("AI provider", "KI-Anbieter")}</legend>
              <label className={provider === "none" ? "ai-provider-option selected" : "ai-provider-option"}>
                <input checked={provider === "none"} name="ai-provider" onChange={() => setProvider("none")} type="radio" />
                <span className="ai-provider-option-icon"><ShieldCheck /></span>
                <span className="ai-provider-option-copy"><strong>{tr("Continue without AI", "Ohne KI fortfahren")}</strong><small>{tr("Uses deterministic analysis only. No data is sent to an AI provider.", "Verwendet nur deterministische Analyse. Es werden keine Daten an einen KI-Anbieter gesendet.")}</small></span>
                <span aria-hidden="true" className="ai-provider-option-check"><Check /></span>
              </label>
              <label className={provider === "openai" ? "ai-provider-option selected" : "ai-provider-option"}>
                <input checked={provider === "openai"} name="ai-provider" onChange={() => setProvider("openai")} type="radio" />
                <span className="ai-provider-option-icon"><Bot /></span>
                <span className="ai-provider-option-copy"><strong>OpenAI</strong><small>{tr("Full AI prioritization, explanations, Agent, and web evidence. Requires your API key.", "Vollständige KI-Priorisierung, Erklärungen, Agent und Webquellen. Erfordert Ihren API-Schlüssel.")}</small></span>
                <span aria-hidden="true" className="ai-provider-option-check"><Check /></span>
              </label>
              {provider === "openai" && (
                <div className="ai-provider-fields">
                  <input aria-label={tr("OpenAI API key", "OpenAI-API-Schlüssel")} autoComplete="off" onChange={(event) => setApiKey(event.target.value)} placeholder={settings?.openai_api_key_configured ? tr("Saved key will be used", "Gespeicherter Schlüssel wird verwendet") : "sk-..."} type="password" value={apiKey} />
                  <select aria-label={tr("OpenAI model", "OpenAI-Modell")} onChange={(event) => setModel(event.target.value)} value={model}>
                    {(settings?.openai_model_choices ?? [model]).map((choice) => <option key={choice} value={choice}>{choice}</option>)}
                  </select>
                </div>
              )}
            </fieldset>
            {status && <p aria-live="polite" className="settings-message">{status}</p>}
          </div>
        ) : (
          <div className="onboarding-content">
            <div className="onboarding-icon"><Database /></div>
            <p className="eyebrow">{tr("Ready", "Bereit")}</p>
            <h2 id="onboarding-title">{tr("Import your first work file", "Importieren Sie Ihre erste Arbeitsdatei")}</h2>
            <p>{tr("Choose a CSV or XLSX file, then confirm the item, activity, and timestamp columns.", "Wählen Sie eine CSV- oder XLSX-Datei und bestätigen Sie Vorgang, Aktivität und Zeitstempel.")}</p>
            <div className="onboarding-note"><ShieldCheck />{tr("Confirmed imports and settings stay on this computer. Data is sent externally only when the selected AI feature is used.", "Bestätigte Importe und Einstellungen bleiben auf diesem Computer. Daten werden nur bei Nutzung der gewählten KI-Funktion extern gesendet.")}</div>
          </div>
        )}

        <footer className="onboarding-actions">
          {step === 0 ? (
            <button disabled={saving || !settings} onClick={() => void saveChoice()} type="button">{saving ? tr("Saving...", "Speichern...") : tr("Save and continue", "Speichern und fortfahren")}</button>
          ) : (
            <button onClick={onFinish} type="button">{tr("Import a log", "Log importieren")}</button>
          )}
        </footer>
      </section>
    </div>
  );
}
