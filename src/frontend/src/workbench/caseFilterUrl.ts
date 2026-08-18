import { caseFilterParams } from "../api/cases";
import type { CaseFilterContext } from "../types/api";

const CASE_FILTER_URL_KEYS = [
  "filter_key",
  "start_time",
  "end_time",
  "variant",
  "min_duration_seconds",
  "max_duration_seconds",
  "activity",
  "attribute_column",
  "attribute_value",
] as const;

export function readCaseFilterFromUrl(params: URLSearchParams): CaseFilterContext {
  if (!CASE_FILTER_URL_KEYS.some((key) => params.has(key))) return { preset: "all" };
  const number = (key: string) => {
    const value = params.get(key);
    if (!value) return null;
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  };
  return {
    preset: params.get("filter_key"),
    start_time: params.get("start_time"),
    end_time: params.get("end_time"),
    variants: params.getAll("variant"),
    min_duration_seconds: number("min_duration_seconds"),
    max_duration_seconds: number("max_duration_seconds"),
    activity: params.get("activity"),
    attribute_column: params.get("attribute_column"),
    attribute_value: params.get("attribute_value"),
  };
}

export function writeCaseFilterToUrl(params: URLSearchParams, context: CaseFilterContext): void {
  CASE_FILTER_URL_KEYS.forEach((key) => params.delete(key));
  if (context.preset === "all" && countCaseFilters(context) === 0) return;
  caseFilterParams(context).forEach((value, key) => params.append(key, value));
}

export function sameCaseFilter(left: CaseFilterContext, right: CaseFilterContext): boolean {
  const normalized = (context: CaseFilterContext) => [...caseFilterParams(context).entries()]
    .sort(([leftKey, leftValue], [rightKey, rightValue]) => (
      leftKey.localeCompare(rightKey) || leftValue.localeCompare(rightValue)
    ))
    .map(([key, value]) => `${key}=${value}`)
    .join("&");
  return normalized(left) === normalized(right);
}

export function countCaseFilters(context: CaseFilterContext): number {
  return [
    Boolean(context.preset && context.preset !== "all"),
    Boolean(context.start_time),
    Boolean(context.end_time),
    Boolean(context.activity),
    Boolean(context.variant || context.variants?.length),
    context.min_duration_seconds != null,
    context.max_duration_seconds != null,
    Boolean(context.attribute_column && context.attribute_value),
  ].filter(Boolean).length;
}
