import type { RunArtifact } from "../types/api";

export function artifactRows(artifacts: RunArtifact[]): string[][] {
  return artifacts.map((artifact) => [
    artifact.filename,
    artifact.kind,
    formatBytes(artifact.size_bytes),
    artifact.created_at,
  ]);
}

export function formatBytes(value: number): string {
  if (value === 0) return "0 B";
  if (!Number.isFinite(value) || value < 0) return "Not available";
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / 1024 / 1024).toFixed(1)} MB`;
}
