import type { LogProfileResponse, LogUploadResponse } from "../types/api";

export type WorkbenchProfile = {
  logName: string;
  caseCount: string;
  eventCount: string;
  activityCount: string;
  timeRange: string;
  averageDuration: string;
  medianDuration: string;
  validationIssues: string[];
  detectedColumns: string[][];
  topActivities: string[][];
  topVariants: string[][];
  bottlenecks: string[][];
};

export function adaptProfile(
  profile: LogProfileResponse | null,
  log: LogUploadResponse | null,
): WorkbenchProfile | null {
  if (!profile) return null;

  return {
    logName: log?.original_filename ?? profile.log_id,
    caseCount: formatNumber(profile.case_count),
    eventCount: formatNumber(profile.event_count),
    activityCount: formatNumber(profile.activity_count),
    timeRange: formatRange(profile.time_range?.start, profile.time_range?.end),
    averageDuration: formatSeconds(profile.average_case_duration_seconds),
    medianDuration: formatSeconds(profile.median_case_duration_seconds),
    validationIssues: profile.validation_issues.map((issue) => `${issue.severity}: ${issue.message}`),
    detectedColumns: profile.columns.map((column) => [columnRole(column, profile), column, ""]),
    topActivities: profile.top_activities.map((row) => [
      String(row.name ?? "Unknown"),
      formatNumber(row.count),
    ]),
    topVariants: profile.top_variants.map((row) => [
      String(row.variant ?? "Unknown"),
      formatNumber(row.count),
    ]),
    bottlenecks: profile.simple_bottleneck_candidates.map((row) => [
      String(row.transition ?? "Unknown transition"),
      formatSeconds(row.average_waiting_seconds),
    ]),
  };
}

function columnRole(column: string, profile: LogProfileResponse): string {
  const mapping = profile.detected_mapping;
  if (column === mapping.case_id_column) return "Case ID";
  if (column === mapping.activity_column) return "Activity";
  if (column === mapping.timestamp_column) return "Timestamp";
  if (column === mapping.resource_column) return "Resource";
  return "Attribute";
}

function formatNumber(value: number | null | undefined): string {
  return value == null ? "Not available" : value.toLocaleString();
}

export function formatSeconds(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "Not available";
  const hours = value / 3600;
  if (hours < 48) return `${hours.toFixed(1)}h`;
  return `${(hours / 24).toFixed(1)}d`;
}

function formatRange(start?: string | null, end?: string | null): string {
  if (!start && !end) return "Not available";
  return `${formatLogTimestamp(start) ?? "unknown"}\n${formatLogTimestamp(end) ?? "unknown"}`;
}

function formatLogTimestamp(value?: string | null): string | null {
  if (!value) return null;
  return value
    .replace("T", " ")
    .replace(/\.\d+/, "")
    .replace(/(?:Z|[+-]\d{2}:?\d{2})$/, "");
}
