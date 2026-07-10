import UploadCard from "../components/UploadCard";
import type { LogUploadResponse } from "../types/api";

type Props = {
  onUploaded: (log: LogUploadResponse) => void;
};

export default function UploadPage({ onUploaded }: Props) {
  return <UploadCard onUploaded={onUploaded} />;
}
