import { apiFetch } from "./client";

export type HealthResponse = {
  status: string;
  service: string;
  ai_configured: boolean;
  ai_provider: "none" | "openai";
  ai_model: string;
};

export function getHealth(): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/health");
}
