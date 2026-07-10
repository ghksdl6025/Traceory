import { useState } from "react";
import { uploadLog } from "../api/logs";
import type { LogUploadResponse } from "../types/api";
import ErrorMessage from "./ErrorMessage";

type Props = {
  onUploaded: (log: LogUploadResponse) => void;
};

export default function UploadCard({ onUploaded }: Props) {
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function submit() {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      onUploaded(await uploadLog(file));
    } catch (exc) {
      setError(exc);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="import-card">
      <h2>Import CSV event log</h2>
      <p className="muted">
        Upload a CSV event log. The local backend profiles the log and the agent uses aggregated process evidence for analysis.
      </p>
      <label className="drop-zone">
        <input accept=".csv" type="file" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
        <span>{file ? file.name : "Choose a CSV file"}</span>
      </label>
      <button disabled={!file || busy} onClick={submit}>
        {busy ? "Uploading..." : "Upload CSV"}
      </button>
      <ErrorMessage error={error} />
    </section>
  );
}
