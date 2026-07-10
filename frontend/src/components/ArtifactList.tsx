import { artifactUrl } from "../api/client";
import type { RunArtifact } from "../types/api";

type Props = {
  runId: string;
  artifacts: RunArtifact[];
};

export default function ArtifactList({ runId, artifacts }: Props) {
  if (!artifacts.length) {
    return (
      <section className="panel">
        <h2>Artifacts</h2>
        <p className="muted">No artifacts available yet.</p>
      </section>
    );
  }
  return (
    <section className="panel">
      <h2>Artifacts</h2>
      <table>
        <thead>
          <tr>
            <th>File</th>
            <th>Kind</th>
            <th>Size</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {artifacts.map((artifact) => (
            <tr key={artifact.artifact_id}>
              <td>{artifact.filename}</td>
              <td>{artifact.kind}</td>
              <td>{formatBytes(artifact.size_bytes)}</td>
              <td>
                <a href={artifactUrl(runId, artifact.artifact_id)} target="_blank" rel="noreferrer">
                  Open
                </a>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  return `${Math.round(bytes / 1024)} KB`;
}
