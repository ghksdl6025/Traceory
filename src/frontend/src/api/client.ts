const configuredApiBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim();

export const API_BASE_URL =
  import.meta.env.MODE === "desktop"
    ? ""
    : configuredApiBaseUrl || (import.meta.env.PROD ? "" : "http://localhost:8000");

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public detail: unknown,
  ) {
    super(message);
  }
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, init);
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    throw new ApiError(readMessage(detail) ?? response.statusText, response.status, detail);
  }
  return response.json() as Promise<T>;
}

export function artifactUrl(runId: string, artifactId: string): string {
  return `${API_BASE_URL}/api/runs/${runId}/artifacts/${artifactId}`;
}

export function errorMessage(error: unknown, fallback = "Request failed."): string {
  return error instanceof Error ? error.message : fallback;
}

function readMessage(detail: unknown): string | null {
  if (!detail || typeof detail !== "object") return null;
  const value = (detail as { detail?: unknown }).detail;
  if (typeof value === "string") return value;
  if (value && typeof value === "object" && "message" in value) {
    return String((value as { message: unknown }).message);
  }
  return null;
}
