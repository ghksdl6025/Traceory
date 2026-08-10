import type { ReactNode } from "react";
import { tr } from "../../locale";

type StoryMessageProps = {
  title: string;
  children: ReactNode;
  tone?: "neutral" | "danger";
  action?: ReactNode;
};

export function StoryMessage({ title, children, tone = "neutral", action }: StoryMessageProps) {
  return (
    <section className={`process-story-message ${tone}`} aria-live={tone === "danger" ? "assertive" : "polite"}>
      <h2>{title}</h2>
      <p>{children}</p>
      {action}
    </section>
  );
}

export function StoryError({ message }: { message: string }) {
  return (
    <div className="process-story-compact-error" role="alert">
      <strong>{tr("Could not load this", "Dieser Inhalt konnte nicht geladen werden")}</strong>
      <details>
        <summary>{tr("Details", "Details")}</summary>
        <p>{message}</p>
      </details>
    </div>
  );
}
