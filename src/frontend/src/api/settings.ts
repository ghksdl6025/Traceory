import { apiFetch } from "./client";

export type AppSettings = {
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

export function getAppSettings(): Promise<AppSettings> {
  return apiFetch<AppSettings>("/api/settings");
}

export function updateAppSettings(payload: {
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
