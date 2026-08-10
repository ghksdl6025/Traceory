export type AppLocale = "en" | "de";

const STORAGE_KEY = "traceory:locale";
let currentLocale: AppLocale =
  window.localStorage.getItem(STORAGE_KEY) === "de"
    ? "de"
    : window.localStorage.getItem(STORAGE_KEY) === "en"
      ? "en"
      : window.navigator.language.toLowerCase().startsWith("de") ? "de" : "en";

export function getAppLocale(): AppLocale {
  return currentLocale;
}

export function setAppLocale(locale: AppLocale): void {
  currentLocale = locale;
  window.localStorage.setItem(STORAGE_KEY, locale);
  document.documentElement.lang = locale;
}

export function tr(english: string, german: string): string {
  return currentLocale === "de" ? german : english;
}

export function localeTag(): string {
  return currentLocale === "de" ? "de-DE" : "en-US";
}
