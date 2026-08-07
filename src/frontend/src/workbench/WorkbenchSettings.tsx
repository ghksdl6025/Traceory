import { useEffect, useState } from "react";
import { Trash2 } from "lucide-react";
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
import { tr } from "../locale";

import { Metric, PageIntro, readUiError } from "./WorkbenchUi";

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
  onCheckUpdate,
  onOpenUpdate,
  onSaved,
  onStartOnboarding,
  updateInfo,
}: {
  onCheckUpdate: () => Promise<UpdateInfo>;
  onOpenUpdate: () => void;
  onSaved: () => Promise<void>;
  onStartOnboarding: () => void;
  updateInfo: UpdateInfo | null;
}) {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [provider, setProvider] = useState<AppSettings["ai_provider"]>("none");
  const [apiKey, setApiKey] = useState("");
  const [model, setModel] = useState("gpt-5-nano");
  const [status, setStatus] = useState("");
  const [updateStatus, setUpdateStatus] = useState("");

  useEffect(() => {
    getAppSettings().then((next) => {
      setSettings(next);
      setProvider(next.ai_provider);
      setModel(next.openai_model);
    }).catch((error) => setStatus(readUiError(error)));
  }, []);

  async function saveSettings() {
    setStatus(tr("Saving...", "Wird gespeichert..."));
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
      setStatus(tr("Settings saved.", "Einstellungen gespeichert."));
    } catch (error) {
      setStatus(readUiError(error));
    }
  }

  async function clearKey() {
    setStatus(tr("Clearing key...", "Schlüssel wird gelöscht..."));
    try {
      const next = await updateAppSettings({ clear_openai_api_key: true, openai_model: model });
      setSettings(next);
      await onSaved();
      setStatus(tr("API key cleared.", "API-Schlüssel gelöscht."));
    } catch (error) {
      setStatus(readUiError(error));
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
    <section className="settings-layout">
      <PageIntro title={tr("Settings", "Einstellungen")} description={tr("Configure the AI provider used for web evidence and agent follow-up.", "Konfigurieren Sie den KI-Anbieter für Webquellen und Agentenantworten.")} />
      <section className="panel settings-card settings-primary">
        <h3>{tr("AI provider", "KI-Anbieter")}</h3>
        <p className="muted">
          {tr("API keys are stored locally with Windows DPAPI encryption. The key is never shown after saving.", "API-Schlüssel werden lokal mit Windows DPAPI verschlüsselt. Nach dem Speichern wird der Schlüssel nicht mehr angezeigt.")}
        </p>
        <label>
          {tr("Provider", "Anbieter")}
          <select onChange={(event) => setProvider(event.target.value as AppSettings["ai_provider"])} value={provider}>
            <option value="none">{tr("No AI", "Keine KI")}</option>
            <option value="openai">OpenAI</option>
          </select>
        </label>
        {provider === "openai" && (
          <>
            <label>
              {tr("OpenAI API key", "OpenAI API-Schlüssel")}
              <input autoComplete="off" onChange={(event) => setApiKey(event.target.value)} placeholder={settings?.openai_api_key_configured ? tr("Key is saved. Enter a new key to replace it.", "Schlüssel gespeichert. Zum Ersetzen neuen Schlüssel eingeben.") : "sk-..."} type="password" value={apiKey} />
            </label>
            <label>
              {tr("Model", "Modell")}
              <select onChange={(event) => setModel(event.target.value)} value={model}>
                {(settings?.openai_model_choices ?? [model]).map((choice) => <option key={choice} value={choice}>{choice}</option>)}
              </select>
            </label>
          </>
        )}
        <div className="button-row">
          <button onClick={saveSettings} type="button">{tr("Save settings", "Einstellungen speichern")}</button>
          <button className="ghost" disabled={!settings?.openai_api_key_configured} onClick={clearKey} type="button">{tr("Clear API key", "API-Schlüssel löschen")}</button>
        </div>
        <div className="settings-summary">
          <Metric label={tr("Provider", "Anbieter")} value={provider === "none" ? tr("No AI", "Keine KI") : "OpenAI"} />
          <Metric label={tr("API key", "API-Schlüssel")} value={settings?.openai_api_key_configured ? tr("Configured", "Konfiguriert") : tr("Not set", "Nicht gesetzt")} />
          <Metric label={tr("Model", "Modell")} value={settings?.openai_model ?? model} />
        </div>
        {status && <p className="muted">{status}</p>}
      </section>
      <div className="settings-side">
        <section className="panel settings-card settings-update">
          <h3>
            {tr("App updates", "App-Updates")}
            {updateInfo?.is_preview && <span className="pill warning update-preview">{tr("Preview", "Vorschau")}</span>}
          </h3>
          <div className="version-row">
            <Metric label={tr("Installed", "Installiert")} value={`v${settings?.app_version ?? "..."}`} />
            <Metric
              label={tr("Latest", "Neueste Version")}
              value={updateInfo ? `v${updateInfo.latest_version}` : tr("Not checked", "Nicht geprüft")}
            />
          </div>
          <div className="button-row">
            <button className="ghost" onClick={() => void checkUpdates()} type="button">{tr("Check for updates", "Nach Updates suchen")}</button>
            {updateInfo?.update_available && (
              <button onClick={onOpenUpdate} type="button">{tr("Update now", "Jetzt aktualisieren")}</button>
            )}
          </div>
          {updateStatus && <p className="settings-message">{updateStatus}</p>}
        </section>
        <section className="panel settings-card settings-help">
          <h3>{tr("Help & onboarding", "Hilfe & Einführung")}</h3>
          <p className="muted">{tr("Review the short guide to importing a log and using optional AI features.", "Öffnen Sie die Kurzanleitung zum Log-Import und zu optionalen KI-Funktionen.")}</p>
          <button className="ghost" onClick={onStartOnboarding} type="button">{tr("Replay guide", "Anleitung erneut anzeigen")}</button>
        </section>
      </div>
      <StorageMaintenancePanel />
    </section>
  );
}

function StorageMaintenancePanel() {
  const [areas, setAreas] = useState<StorageAreaStatus[]>([]);
  const [status, setStatus] = useState("");

  async function refresh() {
    try {
      setAreas((await getStorageStatus()).areas);
    } catch (error) {
      setStatus(readUiError(error));
    }
  }

  useEffect(() => {
    void refresh();
  }, []);

  async function clearCaches() {
    setStatus(tr("Clearing caches...", "Caches werden gelöscht..."));
    await clearStorageCaches();
    await refresh();
    setStatus(tr("Caches cleared.", "Caches gelöscht."));
  }

  async function clearRuntime() {
    setStatus(tr("Clearing runtime artifacts...", "Analysedateien werden gelöscht..."));
    await clearRuntimeArtifacts();
    await refresh();
    setStatus(tr("Runtime artifacts cleared. Uploaded logs and documents were kept.", "Analysedateien gelöscht. Hochgeladene Logs und Dokumente bleiben erhalten."));
  }

  return (
    <section className="panel settings-card settings-storage">
      <div className="storage-card-header">
        <h3>{tr("Local storage", "Lokaler Speicher")}</h3>
        <div className="storage-actions">
          <button aria-label={tr("Clear caches", "Caches löschen")} className="ghost" onClick={() => void clearCaches()} title={tr("Clear caches", "Caches löschen")} type="button">
            <Trash2 aria-hidden="true" size={15} />
            {tr("Caches", "Caches")}
          </button>
          <button aria-label={tr("Clear run artifacts", "Analysedateien löschen")} className="ghost" onClick={() => void clearRuntime()} title={tr("Clear run artifacts", "Analysedateien löschen")} type="button">
            <Trash2 aria-hidden="true" size={15} />
            {tr("Runs", "Läufe")}
          </button>
        </div>
      </div>
      <p className="muted">{tr("Confirmed imports are kept as compressed analysis logs. Documents are user data; caches and run artifacts can be rebuilt.", "Bestätigte Importe werden als komprimierte Analyselogs gespeichert. Dokumente sind Nutzerdaten; Caches und Analysedateien können neu erstellt werden.")}</p>
      <div className="storage-area-list">
        {areas.map((area) => (
          <div key={area.name} className="storage-area-row">
            <span>{area.name}</span>
            <strong>{formatBytes(area.size_bytes)}</strong>
            <small>{area.kind.replace("_", " ")}</small>
          </div>
        ))}
      </div>
      {status && <p className="muted">{status}</p>}
    </section>
  );
}
