import type { ProcessStoryViewModel } from "./adapter";

type StoryFinding = ProcessStoryViewModel["findings"][number];

export function findingDestinationHref(
  story: ProcessStoryViewModel,
  screen: "map" | "cases",
  finding: StoryFinding,
): string {
  const params = new URLSearchParams({
    screen,
    log_id: story.generatedLogId,
    finding: finding.findingId,
    from_story: "1",
    priority_source: story.priority.source,
  });
  if (!story.journeyId.startsWith("log:")) params.set("journey", story.journeyId);
  if (screen === "map") params.set("metric", finding.findingType === "long_wait" ? "performance" : "frequency");
  return `/?${params.toString()}`;
}
