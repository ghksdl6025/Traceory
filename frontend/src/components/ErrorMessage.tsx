type Props = {
  error: unknown;
};

export default function ErrorMessage({ error }: Props) {
  if (!error) return null;
  const message = error instanceof Error ? error.message : String(error);
  return <div className="error">{message}</div>;
}
