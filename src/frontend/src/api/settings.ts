import { apiFetch } from "./client";

export type AppSettings = {
  app_version: string;
  ai_provider: "none" | "openai";
  ai_setup_complete: boolean;
  ai_enabled: boolean;
  openai_api_key_configured: boolean;
  openai_model: string;
  openai_model_choices: string[];
  encryption: string;
};

export type StorageAreaStatus = {
  name: string;
  path: string;
  kind: string;
  size_bytes: number;
};

export type UpdateInfo = {
  current_version: string;
  latest_version: string;
  is_preview: boolean;
  update_available: boolean;
  release_name: string;
  release_notes: string;
  release_url: string;
  installer_url: string | null;
  checksum_url: string | null;
};

export type UpdateProgress = {
  status: "idle" | "downloading" | "ready" | "installing" | "failed";
  progress: number;
  version: string | null;
  message: string | null;
};

export function getAppSettings(): Promise<AppSettings> {
  return apiFetch<AppSettings>("/api/settings");
}

export function updateAppSettings(payload: {
  ai_provider?: "none" | "openai";
  ai_setup_complete?: boolean;
  openai_api_key?: string;
  openai_model?: string;
  clear_openai_api_key?: boolean;
}): Promise<AppSettings> {
  return apiFetch<AppSettings>("/api/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function getStorageStatus(): Promise<{ areas: StorageAreaStatus[] }> {
  return apiFetch<{ areas: StorageAreaStatus[] }>("/api/settings/storage");
}

export function clearStorageCaches(): Promise<{ cleared: string[] }> {
  return apiFetch<{ cleared: string[] }>("/api/settings/storage/clear-caches", { method: "POST" });
}

export function clearRuntimeArtifacts(): Promise<{ cleared: string[] }> {
  return apiFetch<{ cleared: string[] }>("/api/settings/storage/clear-runtime-artifacts", { method: "POST" });
}

export function checkForUpdate(): Promise<UpdateInfo> {
  return apiFetch<UpdateInfo>("/api/settings/update");
}

export function startUpdateDownload(): Promise<UpdateProgress> {
  return apiFetch<UpdateProgress>("/api/settings/update/download", { method: "POST" });
}

export function getUpdateProgress(): Promise<UpdateProgress> {
  return apiFetch<UpdateProgress>("/api/settings/update/download");
}

export function installDownloadedUpdate(): Promise<UpdateProgress> {
  return apiFetch<UpdateProgress>("/api/settings/update/install", { method: "POST" });
}
