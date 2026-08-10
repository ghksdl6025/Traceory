export type RunUrlContext = {
  runId: string | null;
  logId?: string | null;
  experience?: "workbench" | "story";
  screen?: string | null;
};

export function readRunIdFromUrl(search = window.location.search): string | null {
  return new URLSearchParams(search).get("run_id")?.trim() || null;
}

export function buildRunUrl(currentHref: string, context: RunUrlContext): string {
  const url = new URL(currentHref, "http://localhost");
  updateParameter(url.searchParams, "run_id", context.runId);
  if (context.logId !== undefined) updateParameter(url.searchParams, "log_id", context.logId);
  if (context.experience !== undefined) url.searchParams.set("experience", context.experience);
  if (context.screen !== undefined) updateParameter(url.searchParams, "screen", context.screen);
  return `${url.pathname}${url.search}${url.hash}`;
}

export function replaceCurrentRunUrl(context: RunUrlContext): void {
  window.history.replaceState(null, "", buildRunUrl(window.location.href, context));
}

function updateParameter(params: URLSearchParams, name: string, value: string | null): void {
  if (value?.trim()) params.set(name, value.trim());
  else params.delete(name);
}
