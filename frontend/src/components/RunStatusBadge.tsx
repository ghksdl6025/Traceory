type Props = {
  lifecycleStatus?: string | null;
  runtimeStatus?: string | null;
};

export default function RunStatusBadge({ lifecycleStatus, runtimeStatus }: Props) {
  return (
    <span className={`badge ${lifecycleStatus ?? "unknown"}`}>
      {lifecycleStatus ?? "unknown"}
      {runtimeStatus ? ` / ${runtimeStatus}` : ""}
    </span>
  );
}
