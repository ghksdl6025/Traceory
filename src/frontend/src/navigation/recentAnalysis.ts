const LAST_OPENED_LOG_KEY = "traceory:last-opened-log-id";

export function readLastOpenedLogId(): string | null {
  return window.localStorage.getItem(LAST_OPENED_LOG_KEY);
}

export function rememberLastOpenedLog(logId: string): void {
  window.localStorage.setItem(LAST_OPENED_LOG_KEY, logId);
}

export function forgetLastOpenedLog(logId: string): void {
  if (readLastOpenedLogId() === logId) window.localStorage.removeItem(LAST_OPENED_LOG_KEY);
}
