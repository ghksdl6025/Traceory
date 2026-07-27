import type { ProcessStoryViewModel } from "./adapter";

export type ProcessStoryDisplayState = "ready" | "loading" | "empty" | "degraded" | "failed";

type ProcessStoryViewProps = {
  story?: ProcessStoryViewModel;
  state?: ProcessStoryDisplayState;
  errorMessage?: string;
  onRetry?: () => void;
};

function formatDuration(seconds: number | null): string {
  if (seconds === null) return "Timing unavailable";
  if (seconds < 3600) return `${Math.round(seconds / 60)} min typical wait`;
  return `${(seconds / 3600).toFixed(seconds % 3600 === 0 ? 0 : 1)}h typical wait`;
}

function StoryMessage({ title, children, tone = "neutral", action }: { title: string; children: React.ReactNode; tone?: "neutral" | "danger"; action?: React.ReactNode }) {
  return (
    <section className={`process-story-message ${tone}`} aria-live={tone === "danger" ? "assertive" : "polite"}>
      <h2>{title}</h2>
      <p>{children}</p>
      {action}
    </section>
  );
}

export function ProcessStoryView({ story, state = "ready", errorMessage, onRetry }: ProcessStoryViewProps) {
  if (state === "loading") {
    return (
      <section className="process-story" aria-busy="true" aria-label="Building your process story">
        <p className="eyebrow">Current process</p>
        <div className="process-story-skeleton title" />
        <p className="process-story-loading-copy">Finding the work sequence and checking timing.</p>
        <div className="process-story-path process-story-skeletons" aria-hidden="true">
          {[1, 2, 3, 4].map((item) => <span className="process-story-skeleton stage" key={item} />)}
        </div>
      </section>
    );
  }

  if (state === "failed") {
    return (
      <StoryMessage
        action={onRetry && <button onClick={onRetry} type="button">Try again</button>}
        title="Traceory could not build this process story"
        tone="danger"
      >
        {errorMessage ?? "Please check the selected files and mappings, then try again."}
      </StoryMessage>
    );
  }

  if (state === "empty" || !story) {
    return <StoryMessage title="A process story is not available yet">These rows do not show a reliable sequence of work. Check the case, activity, and time columns, or choose another file.</StoryMessage>;
  }

  const priorityFinding = story.findings.find((finding) => finding.findingId === story.priorityFindingId) ?? story.findings[0];
  const orderedStages = [...story.stages].sort((left, right) => left.position - right.position);

  return (
    <section className="process-story" aria-label={`${story.title} process story`}>
      <header className="process-story-header">
        <div>
          <p className="eyebrow">Current process</p>
          <h1>{story.title}</h1>
          <p>{story.summary}</p>
        </div>
        <p className="process-story-scope">{story.scope.caseCount.toLocaleString()} {story.perspective.caseLabel.toLowerCase()}s in scope</p>
      </header>

      {state === "degraded" && (
        <StoryMessage title="Some process details are unavailable">The work sequence is available, but at least one timing comparison could not be completed.</StoryMessage>
      )}

      <ol className="process-story-path" aria-label="Main process path">
        {orderedStages.map((stage, index) => (
          <li className="process-story-stage" key={stage.stageId}>
            <div className="process-story-stage-card">
              <span className="process-story-stage-position">{stage.isStart ? "Start" : stage.isEnd ? "End" : `Step ${index + 1}`}</span>
              <strong>{stage.label}</strong>
              <span>{formatDuration(stage.medianDurationSeconds)}</span>
            </div>
            {index < orderedStages.length - 1 && <span className="process-story-transition" aria-hidden="true">→</span>}
          </li>
        ))}
      </ol>
      <p className="sr-only">{orderedStages.map((stage) => stage.label).join(", then ")}.</p>

      {priorityFinding && (
        <section className="process-story-finding" aria-labelledby="process-story-finding-title">
          <p className="eyebrow">What Traceory found</p>
          <h2 id="process-story-finding-title">Check first: {priorityFinding.title}</h2>
          <p>{priorityFinding.observedFact}</p>
          <span>{priorityFinding.affectedCaseCount.toLocaleString()} {story.perspective.caseLabel.toLowerCase()}s affected</span>
        </section>
      )}

      {story.limitations.length > 0 && (
        <section className="process-story-limitations" aria-labelledby="process-story-limitations-title">
          <h2 id="process-story-limitations-title">What to keep in mind</h2>
          <ul>{story.limitations.map((limitation) => <li key={limitation.code}>{limitation.message}</li>)}</ul>
        </section>
      )}
    </section>
  );
}
