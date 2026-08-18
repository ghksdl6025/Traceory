import { useEffect, useRef, useState } from "react";
import { Bot, Check, Database, ShieldCheck } from "lucide-react";
import { getAppSettings, updateAppSettings, type AppSettings } from "../api/settings";
import { getAppLocale, setAppLocale, tr, type AppLocale } from "../locale";

type AiProvider = AppSettings["ai_provider"];

export function OnboardingGuide({
  onFinish,
  onSaved,
}: {
  onFinish: () => void;
  onSaved: () => Promise<void>;
}) {
  const [step, setStep] = useState(0);
  const [locale, setLocale] = useState<AppLocale>(getAppLocale);
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [provider, setProvider] = useState<AiProvider | null>(null);
  const [apiKey, setApiKey] = useState("");
  const [model, setModel] = useState("gpt-5-nano");
  const [status, setStatus] = useState("");
  const [settingsLoading, setSettingsLoading] = useState(true);
  const [settingsLoadFailed, setSettingsLoadFailed] = useState(false);
  const [saving, setSaving] = useState(false);
  const dialogRef = useRef<HTMLElement>(null);
  const onFinishRef = useRef(onFinish);
  onFinishRef.current = onFinish;

  function loadSettings() {
    setSettingsLoading(true);
    setSettingsLoadFailed(false);
    setStatus("");
    getAppSettings().then((next) => {
      setSettings(next);
      setModel(next.openai_model);
      setProvider(next.ai_setup_complete ? next.ai_provider : "none");
    }).catch(() => {
      setProvider("none");
      setSettingsLoadFailed(true);
      setStatus(tr(
        "AI settings are unavailable. Continue offline or try again.",
        "KI-Einstellungen sind nicht verfügbar. Fahren Sie offline fort oder versuchen Sie es erneut.",
      ));
    }).finally(() => setSettingsLoading(false));
  }

  useEffect(() => {
    loadSettings();
  }, []);

  useEffect(() => {
    const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const focusableSelector = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
    const focusable = () => Array.from(dialogRef.current?.querySelectorAll<HTMLElement>(focusableSelector) ?? []).filter((element) => element.getClientRects().length > 0);
    const focusDialog = window.requestAnimationFrame(() => (dialogRef.current?.querySelector<HTMLElement>("[autofocus]") ?? focusable()[0])?.focus());
    const keepFocusInside = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onFinishRef.current();
        return;
      }
      if (event.key !== "Tab") return;
      const controls = focusable();
      if (!controls.length) return;
      const first = controls[0];
      const last = controls[controls.length - 1];
      if (!dialogRef.current?.contains(document.activeElement) || (event.shiftKey && document.activeElement === first) || (!event.shiftKey && document.activeElement === last)) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
      }
    };
    window.addEventListener("keydown", keepFocusInside);
    return () => {
      window.cancelAnimationFrame(focusDialog);
      window.removeEventListener("keydown", keepFocusInside);
      if (previousFocus?.isConnected) previousFocus.focus();
    };
  }, []);

  function changeLocale(nextLocale: AppLocale) {
    setAppLocale(nextLocale);
    setLocale(nextLocale);
  }

  async function saveChoice() {
    if (!provider) {
      setStatus(tr("Choose one option to continue.", "Wählen Sie eine Option, um fortzufahren."));
      return;
    }
    if (provider === "openai" && !apiKey && !settings?.openai_api_key_configured) {
      setStatus(tr("Enter an OpenAI API key to use OpenAI.", "Geben Sie einen OpenAI-API-Schlüssel ein."));
      return;
    }
    if (provider === "none" && settingsLoadFailed) {
      setStatus(tr(
        "AI settings could not be saved. Deterministic analysis is still ready.",
        "KI-Einstellungen konnten nicht gespeichert werden. Die deterministische Analyse ist weiterhin bereit.",
      ));
      setStep(1);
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
      if (provider === "none") {
        setStatus(tr(
          "The AI choice could not be saved. Deterministic analysis is still ready.",
          "Die KI-Auswahl konnte nicht gespeichert werden. Die deterministische Analyse ist weiterhin bereit.",
        ));
        setStep(1);
      } else {
        setStatus(tr("Could not save AI settings.", "KI-Einstellungen konnten nicht gespeichert werden."));
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="onboarding-backdrop">
      <section aria-labelledby="onboarding-title" aria-modal="true" className="onboarding-dialog" ref={dialogRef} role="dialog">
        <aside className="onboarding-intro">
          <div className="brand-lockup">
            <img className="brand-mark" src="/traceory-icon.png" alt="" />
            <span>Traceory</span>
          </div>
          <div>
            <p className="eyebrow">{tr("First time only", "Nur beim ersten Mal")}</p>
            <h1>{tr("Start in the language of your work.", "Starten Sie in der Sprache Ihrer Arbeit.")}</h1>
            <p>{tr("A spreadsheet is enough. File understanding and core problem review work without AI.", "Eine Tabelle genügt. Dateiverständnis und die Prüfung wichtiger Probleme funktionieren ohne KI.")}</p>
          </div>
          <small>{tr("Settings can be changed later. Your source file is not modified.", "Einstellungen können später geändert werden. Ihre Quelldatei wird nicht verändert.")}</small>
        </aside>
        <div className="onboarding-panel">
        <header className="onboarding-header">
          <span>{tr(`Step ${step + 1} of 2`, `Schritt ${step + 1} von 2`)}</span>
          <button className="ghost" onClick={onFinish} type="button">{tr("Go to import", "Zum Import")}</button>
        </header>
        <div className="onboarding-progress" aria-hidden="true">
          {[0, 1].map((index) => <span className={index <= step ? "active" : ""} key={index} />)}
        </div>

        {step === 0 ? (
          <div className="onboarding-content">
            <div className="onboarding-icon"><Bot /></div>
            <p className="eyebrow">{tr("AI setup", "KI-Einrichtung")}</p>
            <h2 id="onboarding-title">{tr("Would you like to use AI?", "Möchten Sie KI verwenden?")}</h2>
            <p>{tr("Process maps, problems, items, and evidence work without AI. You can change this later in Settings.", "Prozesskarten, Probleme, Vorgänge und Nachweise funktionieren ohne KI. Sie können dies später ändern.")}</p>
            <label className="onboarding-language">
              <span>{tr("Language", "Sprache")}</span>
              <select onChange={(event) => changeLocale(event.target.value as AppLocale)} value={locale}>
                <option value="en">English</option>
                <option value="de">Deutsch</option>
              </select>
            </label>
            <fieldset className="ai-provider-options">
              <legend className="sr-only">{tr("AI provider", "KI-Anbieter")}</legend>
              <label className={provider === "none" ? "ai-provider-option selected" : "ai-provider-option"}>
                <input autoFocus checked={provider === "none"} name="ai-provider" onChange={() => setProvider("none")} type="radio" />
                <span className="ai-provider-option-icon"><ShieldCheck /></span>
                <span className="ai-provider-option-copy"><strong>{tr("Continue without AI", "Ohne KI fortfahren")} <em>{tr("Recommended", "Empfohlen")}</em></strong><small>{tr("Uses deterministic analysis only. No data is sent to an AI provider.", "Verwendet nur deterministische Analyse. Es werden keine Daten an einen KI-Anbieter gesendet.")}</small></span>
                <span aria-hidden="true" className="ai-provider-option-check"><Check /></span>
              </label>
              <label className={provider === "openai" ? "ai-provider-option selected" : "ai-provider-option"}>
                <input checked={provider === "openai"} name="ai-provider" onChange={() => setProvider("openai")} type="radio" />
                <span className="ai-provider-option-icon"><Bot /></span>
                <span className="ai-provider-option-copy"><strong>OpenAI</strong><small>{tr("Adds ranked findings, explanations, follow-up questions, and current web sources. Requires your API key.", "Fügt priorisierte Befunde, Erklärungen, Rückfragen und aktuelle Webquellen hinzu. Erfordert Ihren API-Schlüssel.")}</small></span>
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
            {status && (
              <div aria-live="polite" className="onboarding-status optional">
                <span>{status}</span>
                {settingsLoadFailed && <button className="ghost" onClick={loadSettings} type="button">{tr("Try again", "Erneut versuchen")}</button>}
              </div>
            )}
          </div>
        ) : (
          <div className="onboarding-content">
            <div className="onboarding-icon"><Database /></div>
            <p className="eyebrow">{tr("Ready", "Bereit")}</p>
            <h2 id="onboarding-title">{tr("Import your first work file", "Importieren Sie Ihre erste Arbeitsdatei")}</h2>
            <p>{tr("Choose a CSV or XLSX file, then confirm the item, activity, and timestamp columns.", "Wählen Sie eine CSV- oder XLSX-Datei und bestätigen Sie Vorgang, Aktivität und Zeitstempel.")}</p>
            <div className="onboarding-note"><ShieldCheck />{tr("Confirmed imports and settings stay on this computer. Data is sent externally only when the selected AI feature is used.", "Bestätigte Importe und Einstellungen bleiben auf diesem Computer. Daten werden nur bei Nutzung der gewählten KI-Funktion extern gesendet.")}</div>
            {status && <div aria-live="polite" className="onboarding-status optional"><span>{status}</span></div>}
          </div>
        )}

        <footer className="onboarding-actions">
          {step === 0 ? (
            <button disabled={saving || settingsLoading || !provider} onClick={() => void saveChoice()} type="button">
              {saving
                ? tr("Saving…", "Speichern…")
                : settingsLoadFailed && provider === "none"
                  ? tr("Continue offline", "Offline fortfahren")
                  : tr("Save and continue", "Speichern und fortfahren")}
            </button>
          ) : (
            <button onClick={onFinish} type="button">{tr("Choose a work file", "Arbeitsdatei auswählen")}</button>
          )}
        </footer>
        </div>
      </section>
    </div>
  );
}
