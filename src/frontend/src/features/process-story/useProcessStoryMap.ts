import { useEffect, useState } from "react";
import { getProcessMap } from "../../api/logs";
import { getVariants } from "../../api/variants";
import type { ProcessMapMetric, ProcessMapResponse, VariantListResponse } from "../../types/api";

export function useProcessStoryMap(logId: string | null, findingType?: string | null) {
  const [processMap, setProcessMap] = useState<ProcessMapResponse | null>(null);
  const [variants, setVariants] = useState<VariantListResponse | null>(null);
  const [metric, setMetric] = useState<ProcessMapMetric>("frequency");
  const [visible, setVisible] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!logId) return;
    let current = true;
    setProcessMap(null);
    setError("");
    getProcessMap(logId, metric)
      .then((map) => { if (current) setProcessMap(map); })
      .catch((loadError: unknown) => {
        if (current) setError(loadError instanceof Error ? loadError.message : "The process map could not be loaded.");
      });
    return () => { current = false; };
  }, [metric, logId]);

  useEffect(() => {
    if (!logId) return;
    let current = true;
    getVariants(logId, 50)
      .then((response) => { if (current) setVariants(response); })
      .catch(() => { if (current) setVariants(null); });
    return () => { current = false; };
  }, [logId]);

  useEffect(() => {
    if (findingType) setMetric(findingType === "long_wait" ? "performance" : "frequency");
  }, [findingType]);

  return {
    processMap,
    variants,
    metric,
    setMetric,
    visible,
    setVisible,
    error,
  };
}
