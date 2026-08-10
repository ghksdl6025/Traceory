import { useEffect, useState, type FormEvent } from "react";
import { CircleHelp, Download, Eye, EyeOff, Languages, ShieldCheck, Sparkles, Trash2 } from "lucide-react";
import { formatBytes } from "../adapters/artifactAdapter";
import {
  clearRuntimeArtifacts,
  clearStorageCaches,
  getAppSettings,
  getStorageStatus,
  updateAppSettings,
  type AppSettings,
  type StorageAreaStatus,
  type UpdateInfo,
  type UpdateProgress,
} from "../api/settings";
import { tr, type AppLocale } from "../locale";

import { readUiError } from "./WorkbenchUi";

export function UpdateDialog({
  info,
  onAutomatic,
  onClose,
  progress,
}: {
  info: UpdateInfo;
  onAutomatic: () => void;
  onClose: () => void;
  progress: UpdateProgress | null;
}) {
  if (progress && progress.status !== "idle") {
    return (
      <div className="update-screen" role="dialog" aria-modal="true" aria-label={tr("Traceory update", "Traceory-Update")}>
        <img src="/traceory-icon.png" alt="" />
        <h2>{progress.status === "failed" ? tr("Update failed", "Update fehlgeschlagen") : tr("Updating Traceory", "Traceory wird aktualisiert")}</h2>
        <p>{progress.message}</p>
        <progress max="100" value={progress.progress} />
        <strong>{progress.progress}%</strong>
        {(progress.status === "failed" || progress.status === "ready") && (
          <div className="update-actions">
            <a className="button-link" href={info.release_url} rel="noreferrer" target="_blank">
              {tr("Download manually", "Manuell herunterladen")}
            </a>
            <button className="ghost" onClick={onClose} type="button">{tr("Close", "Schließen")}</button>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="onboarding-backdrop">
      <section className="update-dialog" role="dialog" aria-modal="true" aria-labelledby="update-title">
        <div className="update-heading">
          <img src="/traceory-icon.png" alt="" />
          <div>
            <p className="eyebrow">
              {tr("Update available", "Update verfügbar")}
              {info.is_preview && <span className="pill warning update-preview">{tr("Preview", "Vorschau")}</span>}
            </p>
            <h2 id="update-title">Traceory v{info.latest_version}</h2>
          </div>
        </div>
        <p>{tr("A new version is ready. Would you like to update now?", "Eine neue Version ist verfügbar. Möchten Sie jetzt aktualisieren?")}</p>
        <div className="update-actions">
          <a className="ghost button-link" href={info.release_url} rel="noreferrer" target="_blank">
            {tr("Release notes", "Versionshinweise")}
          </a>
          <span />
          <button onClick={onAutomatic} type="button">{tr("Automatic", "Automatisch")}</button>
          <a className="ghost button-link" href={info.installer_url ?? info.release_url} rel="noreferrer" target="_blank">
            {tr("Manual", "Manuell")}
          </a>
          <button className="ghost" onClick={onClose} type="button">{tr("Not now", "Nicht jetzt")}</button>
        </div>
      </section>
    </div>
  );
}

export function SettingsScreen({
  locale,
  onCheckUpdate,
  onLocaleChange,
  onOpenUpdate,
  onSaved,
  onStartOnboarding,
  updateInfo,
}: {
  locale: AppLocale;
  onCheckUpdate: () => Promise<UpdateInfo>;
  onLocaleChange: (locale: AppLocale) => void;
  onOpenUpdate: () => void;
  onSaved: () => Promise<void>;
  onStartOnboarding: () => void;
  updateInfo: UpdateInfo | null;
}) {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [provider, setProvider] = useState<AppSettings["ai_provider"]>("none");
  const [apiKey, setApiKey] = useState("");
  const [model, setModel] = useState("gpt-5-nano");
  const [showApiKey, setShowApiKey] = useState(false);
  const [loadStatus, setLoadStatus] = useState<"loading" | "loaded" | "error">("loading");
  const [saving, setSaving] = useState(false);
  const [clearingKey, setClearingKey] = useState(false);
  const [status, setStatus] = useState<{ tone: "success" | "error" | "info"; message: string } | null>(null);
  const [updateStatus, setUpdateStatus] = useState("");

  useEffect(() => {
    void loadSettings();
  }, []);

  async function loadSettings() {
    setLoadStatus("loading");
    setStatus(null);
    try {
      const next = await getAppSettings();
      setSettings(next);
      setProvider(next.ai_provider);
      setModel(next.openai_model);
      setLoadStatus("loaded");
    } catch (error) {
      setLoadStatus("error");
      setStatus({ tone: "error", message: readUiError(error) });
    }
  }

  async function saveSettings(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving) return;
    setSaving(true);
    setStatus({ tone: "info", message: tr("Saving AI settings...", "KI-Einstellungen werden gespeichert...") });
    try {
      const next = await updateAppSettings({
        ai_provider: provider,
        ai_setup_complete: true,
        openai_api_key: apiKey || undefined,
        openai_model: model,
      });
      setSettings(next);
      setProvider(next.ai_provider);
      setModel(next.openai_model);
      setApiKey("");
      await onSaved();
      setStatus({ tone: "success", message: tr("AI settings saved.", "KI-Einstellungen gespeichert.") });
    } catch (error) {
      setStatus({ tone: "error", message: readUiError(error) });
    } finally {
      setSaving(false);
    }
  }

  async function clearKey() {
    if (clearingKey || !window.confirm(tr("Remove the saved OpenAI API key?", "Gespeicherten OpenAI-API-Schlüssel entfernen?"))) return;
    setClearingKey(true);
    setStatus({ tone: "info", message: tr("Removing the saved key...", "Gespeicherter Schlüssel wird entfernt...") });
    try {
      const next = await updateAppSettings({ clear_openai_api_key: true, openai_model: model });
      setSettings(next);
      await onSaved();
      setStatus({ tone: "success", message: tr("Saved API key removed.", "Gespeicherter API-Schlüssel entfernt.") });
    } catch (error) {
      setStatus({ tone: "error", message: readUiError(error) });
    } finally {
      setClearingKey(false);
    }
  }

  async function checkUpdates() {
    setUpdateStatus(tr("Checking for updates...", "Nach Updates wird gesucht..."));
    try {
      const info = await onCheckUpdate();
      setUpdateStatus(
        info.update_available
          ? tr(`Version ${info.latest_version} is available.`, `Version ${info.latest_version} ist verfügbar.`)
          : tr("Traceory is up to date.", "Traceory ist auf dem neuesten Stand."),
      );
    } catch (error) {
      setUpdateStatus(readUiError(error));
    }
  }

  return (
    <section className="settings-page">
      <section className="settings-section settings-language" aria-labelledby="settings-language-title">
        <div className="settings-section-heading">
          <Languages aria-hidden="true" size={22} />
          <div>
            <h2 id="settings-language-title">{tr("Language", "Sprache")}</h2>
            <p>{tr("Use the language that is clearest for your work.", "Verwenden Sie die Sprache, die für Ihre Arbeit am klarsten ist.")}</p>
          </div>
        </div>
        <label className="settings-language-control" htmlFor="settings-language">
          <span>{tr("App language", "App-Sprache")}</span>
          <select id="settings-language" onChange={(event) => onLocaleChange(event.target.value as AppLocale)} value={locale}>
            <option value="en">English</option>
            <option value="de">Deutsch</option>
          </select>
        </label>
      </section>

      <div className="settings-main-grid">
        <form className="settings-section settings-ai" onSubmit={(event) => void saveSettings(event)}>
          <div className="settings-section-heading">
            <Sparkles aria-hidden="true" size={22} />
            <div>
              <h2>{tr("AI assistance", "KI-Unterstützung")}</h2>
              <p>{tr("Optional. Files, findings, and evidence still work without AI.", "Optional. Dateien, Hinweise und Nachweise funktionieren auch ohne KI.")}</p>
            </div>
          </div>

          {loadStatus === "loading" && <p className="settings-inline-status" aria-live="polite">{tr("Loading AI settings...", "KI-Einstellungen werden geladen...")}</p>}
          {loadStatus === "error" && (
            <div className="settings-inline-status error" role="alert">
              <span>{status?.message}</span>
              <button className="ghost" onClick={() => void loadSettings()} type="button">{tr("Try again", "Erneut versuchen")}</button>
            </div>
          )}

          <fieldset className="settings-provider-choices" disabled={loadStatus !== "loaded" || saving}>
            <legend>{tr("Choose how Traceory should help", "Wählen Sie, wie Traceory helfen soll")}</legend>
            <label className={provider === "none" ? "settings-provider-choice selected" : "settings-provider-choice"}>
              <input checked={provider === "none"} name="ai-provider" onChange={() => setProvider("none")} type="radio" value="none" />
              <span>
                <strong>{tr("Continue without AI", "Ohne KI fortfahren")}</strong>
                <small>{tr("Core analysis stays available. No data is sent to an AI provider.", "Die Kernanalyse bleibt verfügbar. Es werden keine Daten an einen KI-Anbieter gesendet.")}</small>
              </span>
            </label>
            <label className={provider === "openai" ? "settings-provider-choice selected" : "settings-provider-choice"}>
              <input checked={provider === "openai"} name="ai-provider" onChange={() => setProvider("openai")} type="radio" value="openai" />
              <span>
                <strong>OpenAI</strong>
                <small>{tr("Adds AI prioritization, explanations, and follow-up questions.", "Ergänzt KI-Priorisierung, Erklärungen und Rückfragen.")}</small>
              </span>
            </label>
          </fieldset>

          {provider === "openai" && (
            <div className="settings-provider-fields">
              <label htmlFor="settings-api-key">
                <span>{tr("OpenAI API key", "OpenAI API-Schlüssel")}</span>
                <small>{settings?.openai_api_key_configured ? tr("A key is saved on this computer. Enter a new key only to replace it.", "Ein Schlüssel ist auf diesem Computer gespeichert. Geben Sie nur zum Ersetzen einen neuen ein.") : tr("Required to use OpenAI features.", "Für OpenAI-Funktionen erforderlich.")}</small>
              </label>
              <div className="settings-secret-field">
                <input
                  aria-describedby="settings-key-security"
                  autoComplete="off"
                  id="settings-api-key"
                  onChange={(event) => setApiKey(event.target.value)}
                  placeholder={settings?.openai_api_key_configured ? tr("Saved key", "Gespeicherter Schlüssel") : "sk-..."}
                  required={!settings?.openai_api_key_configured}
                  type={showApiKey ? "text" : "password"}
                  value={apiKey}
                />
                <button aria-label={showApiKey ? tr("Hide API key", "API-Schlüssel ausblenden") : tr("Show API key", "API-Schlüssel anzeigen")} className="ghost icon-button" onClick={() => setShowApiKey((visible) => !visible)} type="button">
                  {showApiKey ? <EyeOff aria-hidden="true" size={18} /> : <Eye aria-hidden="true" size={18} />}
                </button>
              </div>
              <p className="settings-field-note" id="settings-key-security">{tr("Saved locally and protected by Windows encryption.", "Lokal gespeichert und durch Windows-Verschlüsselung geschützt.")}</p>

              <details className="settings-advanced">
                <summary>{tr("Advanced AI settings", "Erweiterte KI-Einstellungen")}</summary>
                <label htmlFor="settings-model">
                  <span>{tr("Model", "Modell")}</span>
                  <select id="settings-model" onChange={(event) => setModel(event.target.value)} value={model}>
                    {(settings?.openai_model_choices ?? [model]).map((choice) => <option key={choice} value={choice}>{choice}</option>)}
                  </select>
                </label>
              </details>
            </div>
          )}

          <div className="settings-form-actions">
            <button disabled={saving || loadStatus !== "loaded"} type="submit">{saving ? tr("Saving...", "Wird gespeichert...") : tr("Save AI settings", "KI-Einstellungen speichern")}</button>
            {settings?.openai_api_key_configured && (
              <button className="ghost settings-remove-key" disabled={clearingKey || saving} onClick={() => void clearKey()} type="button">{clearingKey ? tr("Removing...", "Wird entfernt...") : tr("Remove saved key", "Gespeicherten Schlüssel entfernen")}</button>
            )}
          </div>
          {status && loadStatus !== "error" && <p className={`settings-inline-status ${status.tone}`} role={status.tone === "error" ? "alert" : "status"}>{status.message}</p>}
        </form>

        <div className="settings-utility-stack">
          <section className="settings-section settings-privacy" aria-labelledby="settings-privacy-title">
            <div className="settings-section-heading">
              <ShieldCheck aria-hidden="true" size={22} />
              <div>
                <h2 id="settings-privacy-title">{tr("Data and privacy", "Daten und Datenschutz")}</h2>
                <p>{tr("Know what stays on this computer.", "Sehen Sie, was auf diesem Computer bleibt.")}</p>
              </div>
            </div>
            <dl className="settings-trust-list">
              <div><dt>{tr("Work files", "Arbeitsdateien")}</dt><dd>{tr("Stored locally", "Lokal gespeichert")}</dd></div>
              <div>
                <dt>{tr("Saved API key", "Gespeicherter API-Schlüssel")}</dt>
                <dd>{loadStatus === "loading" ? tr("Checking...", "Wird geprüft...") : loadStatus === "error" ? tr("Unavailable", "Nicht verfügbar") : settings?.openai_api_key_configured ? tr("Protected by Windows", "Durch Windows geschützt") : tr("Not stored", "Nicht gespeichert")}</dd>
              </div>
              <div>
                <dt>{tr("AI provider", "KI-Anbieter")}</dt>
                <dd>{loadStatus === "loading" ? tr("Checking...", "Wird geprüft...") : loadStatus === "error" ? tr("Unavailable", "Nicht verfügbar") : settings?.ai_provider === "openai" ? "OpenAI" : tr("Not used", "Nicht verwendet")}</dd>
              </div>
            </dl>
            <details className="settings-advanced settings-storage-disclosure">
              <summary>{tr("Storage details and cleanup", "Speicherdetails und Bereinigung")}</summary>
              <StorageMaintenancePanel />
            </details>
          </section>

          <section className="settings-section settings-update" aria-labelledby="settings-update-title">
            <div className="settings-section-heading">
              <Download aria-hidden="true" size={22} />
              <div>
                <h2 id="settings-update-title">{tr("App updates", "App-Updates")} {updateInfo?.is_preview && <span className="pill warning update-preview">{tr("Preview", "Vorschau")}</span>}</h2>
                <p>{tr(`Installed: v${settings?.app_version ?? "..."}`, `Installiert: v${settings?.app_version ?? "..."}`)}</p>
              </div>
            </div>
            <div className="settings-update-row">
              <span>{updateInfo ? tr(`Latest: v${updateInfo.latest_version}`, `Neueste Version: v${updateInfo.latest_version}`) : tr("Latest version not checked", "Neueste Version nicht geprüft")}</span>
              <div className="button-row">
                <button className="ghost" onClick={() => void checkUpdates()} type="button">{tr("Check for updates", "Nach Updates suchen")}</button>
                {updateInfo?.update_available && <button onClick={onOpenUpdate} type="button">{tr("Update now", "Jetzt aktualisieren")}</button>}
              </div>
            </div>
            {updateStatus && <p className="settings-inline-status" role="status">{updateStatus}</p>}
          </section>

          <section className="settings-section settings-help" aria-labelledby="settings-help-title">
            <div className="settings-section-heading">
              <CircleHelp aria-hidden="true" size={22} />
              <div>
                <h2 id="settings-help-title">{tr("Setup guide", "Einrichtungsanleitung")}</h2>
                <p>{tr("Review language, AI, and file setup.", "Sprache, KI und Dateieinrichtung erneut ansehen.")}</p>
              </div>
            </div>
            <button className="ghost" onClick={onStartOnboarding} type="button">{tr("Replay setup guide", "Einrichtungsanleitung erneut anzeigen")}</button>
          </section>
        </div>
      </div>
    </section>
  );
}

function StorageMaintenancePanel() {
  const [areas, setAreas] = useState<StorageAreaStatus[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");

  async function refresh() {
    setLoading(true);
    try {
      setAreas((await getStorageStatus()).areas);
    } catch (error) {
      setStatus(readUiError(error));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void refresh();
  }, []);

  async function clearCaches() {
    if (busy) return;
    setBusy(true);
    setStatus(tr("Clearing caches...", "Caches werden gelöscht..."));
    try {
      await clearStorageCaches();
      await refresh();
      setStatus(tr("Caches cleared.", "Caches gelöscht."));
    } catch (error) {
      setStatus(readUiError(error));
    } finally {
      setBusy(false);
    }
  }

  async function clearRuntime() {
    if (busy || !window.confirm(tr("Remove saved analysis run files? Imported work files will be kept.", "Gespeicherte Analysedateien entfernen? Importierte Arbeitsdateien bleiben erhalten."))) return;
    setBusy(true);
    setStatus(tr("Clearing runtime artifacts...", "Analysedateien werden gelöscht..."));
    try {
      await clearRuntimeArtifacts();
      await refresh();
      setStatus(tr("Analysis run files removed. Imported work files were kept.", "Analysedateien entfernt. Importierte Arbeitsdateien wurden beibehalten."));
    } catch (error) {
      setStatus(readUiError(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="settings-storage-content">
      <div className="storage-card-header">
        <p>{tr("Caches and analysis run files can be rebuilt. Imported work files are kept.", "Caches und Analysedateien können neu erstellt werden. Importierte Arbeitsdateien bleiben erhalten.")}</p>
        <div className="storage-actions">
          <button aria-label={tr("Clear caches", "Caches löschen")} className="ghost" disabled={busy} onClick={() => void clearCaches()} title={tr("Clear caches", "Caches löschen")} type="button">
            <Trash2 aria-hidden="true" size={15} />
            {tr("Clear caches", "Caches löschen")}
          </button>
          <button aria-label={tr("Remove analysis run files", "Analysedateien entfernen")} className="ghost settings-remove-files" disabled={busy} onClick={() => void clearRuntime()} title={tr("Remove analysis run files", "Analysedateien entfernen")} type="button">
            <Trash2 aria-hidden="true" size={15} />
            {tr("Remove run files", "Analysedateien entfernen")}
          </button>
        </div>
      </div>
      <div className="storage-area-list">
        {loading && <p className="settings-storage-empty">{tr("Checking local storage...", "Lokaler Speicher wird geprüft...")}</p>}
        {!loading && areas.map((area) => (
          <div key={area.name} className="storage-area-row">
            <span>{area.name}</span>
            <strong>{formatBytes(area.size_bytes)}</strong>
            <small>{area.kind.replace("_", " ")}</small>
          </div>
        ))}
        {!loading && !areas.length && <p className="settings-storage-empty">{tr("Nothing is stored in these areas yet.", "In diesen Bereichen ist noch nichts gespeichert.")}</p>}
      </div>
      {status && <p className="settings-inline-status" role="status">{status}</p>}
    </div>
  );
}
