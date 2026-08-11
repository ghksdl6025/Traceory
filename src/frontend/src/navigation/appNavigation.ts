const storyScreens = new Set(["home", "process", "files"]);

export function isStoryScreen(screen: string | null): screen is "home" | "process" | "files" {
  return screen !== null && storyScreens.has(screen);
}

export function normalizeAppLocation(): URLSearchParams {
  const params = new URLSearchParams(window.location.search);
  const legacyStoryScreen = params.get("story_screen");
  if (!params.get("screen") && isStoryScreen(legacyStoryScreen)) {
    params.set("screen", legacyStoryScreen);
  }
  params.delete("story_screen");
  params.delete("experience");
  return params;
}

export function replaceWithNormalizedLocation(params = normalizeAppLocation()): void {
  const next = `${window.location.pathname}?${params.toString()}${window.location.hash}`;
  const current = `${window.location.pathname}${window.location.search}${window.location.hash}`;
  if (next !== current) window.history.replaceState(null, "", next);
}

export function navigateInApp(href: string, replace = false): void {
  const target = new URL(href, window.location.href);
  const next = `${target.pathname}${target.search}${target.hash}`;
  if (replace) window.history.replaceState(null, "", next);
  else window.history.pushState(null, "", next);
  window.dispatchEvent(new PopStateEvent("popstate"));
}
