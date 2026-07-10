import { useState } from "react";

const EXAMPLES = [
  "Which steps create the longest delays?",
  "Where do rework loops appear?",
  "What are the most likely improvement opportunities?",
  "Which cases should be reviewed first?",
];

type Props = {
  onSubmit: (question: string) => void;
  busy?: boolean;
  compact?: boolean;
};

export default function AgentQuestionBox({ onSubmit, busy, compact }: Props) {
  const [question, setQuestion] = useState(EXAMPLES[0]);
  const content = (
    <>
      <h2>Agent</h2>
      <textarea value={question} onChange={(event) => setQuestion(event.target.value)} rows={compact ? 4 : 3} />
      <div className="example-list">
        {EXAMPLES.map((example) => (
          <button className="secondary" key={example} onClick={() => setQuestion(example)}>
            {example}
          </button>
        ))}
      </div>
      <button disabled={!question.trim() || busy} onClick={() => onSubmit(question.trim())}>
        {busy ? "Starting..." : "Run agent"}
      </button>
    </>
  );

  return compact ? <div>{content}</div> : <section className="panel">{content}</section>;
}
