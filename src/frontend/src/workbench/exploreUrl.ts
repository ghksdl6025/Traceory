export function updateExploreUrl(
  update: (params: URLSearchParams) => void,
  mode: "push" | "replace" = "push",
) {
  const url = new URL(window.location.href);
  update(url.searchParams);
  const next = `${url.pathname}${url.search}${url.hash}`;
  const current = `${window.location.pathname}${window.location.search}${window.location.hash}`;
  if (next === current) return;
  window.history[mode === "push" ? "pushState" : "replaceState"](null, "", next);
}
