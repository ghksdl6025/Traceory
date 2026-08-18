import { useEffect, useState } from "react";
import { getCaseDetail } from "../../api/cases";
import { getSourceRow } from "../../api/logs";
import type { CaseDetailResponse, SourceRowResponse } from "../../types/api";
import type { ProcessStoryViewModel } from "./adapter";

export type EvidenceRef = ProcessStoryViewModel["findings"][number]["evidenceRefs"][number];
export type StorySelectionKind = "stage" | "finding" | "case" | "source";

export function sourceReferenceKey(reference: EvidenceRef): string {
  return `${reference.source_log_id ?? ""}:${reference.source_row_number ?? ""}`;
}

export function useProcessStorySelection(story?: ProcessStoryViewModel) {
  const [selectedStageId, setSelectedStageId] = useState<string | null>(null);
  const [selectedFindingId, setSelectedFindingId] = useState<string | null>(null);
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);
  const [caseDetail, setCaseDetail] = useState<CaseDetailResponse | null>(null);
  const [caseError, setCaseError] = useState("");
  const [sourceReference, setSourceReference] = useState<EvidenceRef | null>(null);
  const [invalidSelection, setInvalidSelection] = useState(false);
  const [sourceRow, setSourceRow] = useState<SourceRowResponse | null>(null);
  const [sourceError, setSourceError] = useState("");

  useEffect(() => {
    if (!story) return;
    const syncSelection = () => {
      const params = new URLSearchParams(window.location.search);
      const sourceKey = params.get("source");
      const caseId = params.get("case");
      const findingId = params.get("finding");
      const contextFindingId = params.get("context_finding");
      const stageId = params.get("stage");
      const requestedFindingId = contextFindingId ?? findingId;
      const requestedFinding = story.findings.find((item) => item.findingId === requestedFindingId) ?? null;
      const caseFindings = caseId ? story.findings.filter((item) => item.affectedCaseIds.includes(caseId)) : [];
      const sourceFindings = sourceKey
        ? story.findings.filter((item) => item.evidenceRefs.some((reference) => sourceReferenceKey(reference) === sourceKey))
        : [];
      const finding = sourceKey
        ? requestedFinding ?? (sourceFindings.length === 1 ? sourceFindings[0] : null)
        : caseId
          ? requestedFinding ?? (caseFindings.length === 1 ? caseFindings[0] : null)
          : requestedFinding;
      const source = sourceKey && finding
        ? finding.evidenceRefs.find((reference) => sourceReferenceKey(reference) === sourceKey) ?? null
        : null;
      const validCaseId = caseId && finding?.affectedCaseIds.includes(caseId) ? caseId : source?.case_id ?? null;
      const validStageId = stageId && story.stages.some((stage) => stage.stageId === stageId) ? stageId : null;
      setInvalidSelection(Boolean(
        (requestedFindingId && !requestedFinding)
        || (caseId && !validCaseId)
        || (sourceKey && !source)
        || (stageId && !validStageId)
        || (stageId && finding && !finding.stageIds.includes(stageId))
        || (caseId && sourceKey)
        || (findingId && contextFindingId && findingId !== contextFindingId),
      ));
      setSourceReference(source);
      setSelectedCaseId(validCaseId);
      setSelectedFindingId(finding?.findingId ?? null);
      setSelectedStageId(finding?.stageIds[0] ?? validStageId);
    };
    syncSelection();
    window.addEventListener("popstate", syncSelection);
    return () => window.removeEventListener("popstate", syncSelection);
  }, [story]);

  useEffect(() => {
    const anchor = window.location.hash.slice(1)
      || (sourceReference ? "source-row-title" : selectedCaseId ? "selected-case-title" : selectedFindingId ? "selected-finding" : "");
    if (!anchor) return;
    window.requestAnimationFrame(() => document.getElementById(anchor)?.scrollIntoView({ block: "start" }));
  }, [selectedCaseId, selectedFindingId, selectedStageId, sourceReference]);

  useEffect(() => {
    if (!story || !selectedCaseId) {
      setCaseDetail(null);
      setCaseError("");
      return;
    }
    let current = true;
    setCaseDetail(null);
    setCaseError("");
    getCaseDetail(story.generatedLogId, selectedCaseId)
      .then((detail) => { if (current) setCaseDetail(detail); })
      .catch((error: unknown) => {
        if (current) setCaseError(error instanceof Error ? error.message : "This case could not be loaded.");
      });
    return () => { current = false; };
  }, [selectedCaseId, story]);

  useEffect(() => {
    if (!sourceReference?.source_log_id || !sourceReference.source_row_number) {
      setSourceRow(null);
      setSourceError("");
      return;
    }
    let current = true;
    setSourceRow(null);
    setSourceError("");
    getSourceRow(sourceReference.source_log_id, sourceReference.source_row_number)
      .then((row) => { if (current) setSourceRow(row); })
      .catch((error: unknown) => {
        if (current) setSourceError(error instanceof Error ? error.message : "This source row could not be loaded.");
      });
    return () => { current = false; };
  }, [sourceReference]);

  useEffect(() => {
    const closePanel = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (event.key === "/" && !target?.matches("input, textarea, select, [contenteditable='true']")) {
        event.preventDefault();
        const input = document.getElementById("process-story-question") as HTMLTextAreaElement | null;
        input?.scrollIntoView({ behavior: "smooth", block: "center" });
        input?.focus();
        return;
      }
      if (event.key !== "Escape") return;
      if (sourceReference) {
        updateStorySelection("case", selectedCaseId ?? undefined, selectedFindingId);
        setSourceReference(null);
      } else if (selectedCaseId) {
        updateStorySelection("finding", selectedFindingId ?? undefined);
        setSelectedCaseId(null);
      } else if (selectedFindingId) {
        updateStorySelection("stage", selectedStageId ?? undefined);
        setSelectedFindingId(null);
      } else if (selectedStageId) {
        updateStorySelection();
        setSelectedStageId(null);
      } else return;
      window.requestAnimationFrame(() => document.getElementById("process-story-main")?.focus());
    };
    window.addEventListener("keydown", closePanel);
    return () => window.removeEventListener("keydown", closePanel);
  }, [selectedCaseId, selectedFindingId, selectedStageId, sourceReference]);

  function selectStage(stageId: string) {
    updateStorySelection("stage", stageId);
    setSelectedStageId(stageId);
    setSelectedFindingId(null);
    setSelectedCaseId(null);
    setSourceReference(null);
  }

  function selectFinding(findingId: string) {
    const finding = story?.findings.find((item) => item.findingId === findingId);
    updateStorySelection("finding", findingId);
    setSelectedFindingId(findingId);
    setSelectedStageId(finding?.stageIds[0] ?? null);
    setSelectedCaseId(null);
    setSourceReference(null);
    window.requestAnimationFrame(() => document.getElementById("selected-finding")?.scrollIntoView({ behavior: "smooth", block: "start" }));
  }

  function selectCase(caseId: string) {
    updateStorySelection("case", caseId, selectedFindingId);
    setSelectedCaseId(caseId);
    setSourceReference(null);
  }

  function selectSource(reference: EvidenceRef) {
    updateStorySelection("source", sourceReferenceKey(reference), selectedFindingId);
    setSourceReference(reference);
  }

  function close(kind: StorySelectionKind) {
    if (kind === "source" && selectedCaseId) updateStorySelection("case", selectedCaseId, selectedFindingId);
    else if ((kind === "source" || kind === "case") && selectedFindingId) updateStorySelection("finding", selectedFindingId);
    else if (selectedStageId) updateStorySelection("stage", selectedStageId);
    else updateStorySelection();
    if (kind === "source") setSourceReference(null);
    else if (kind === "case") setSelectedCaseId(null);
    else if (kind === "finding") setSelectedFindingId(null);
    else setSelectedStageId(null);
  }

  function showFullProcess() {
    updateStorySelection();
    setInvalidSelection(false);
    setSelectedFindingId(null);
    setSelectedStageId(null);
    setSelectedCaseId(null);
    setSourceReference(null);
    window.requestAnimationFrame(() => document.getElementById("process-story-main")?.focus());
  }

  function recoverCurrentSelection() {
    if (selectedFindingId) updateStorySelection("finding", selectedFindingId);
    else if (selectedStageId) updateStorySelection("stage", selectedStageId);
    else updateStorySelection();
    setInvalidSelection(false);
  }

  return {
    selectedStageId,
    selectedFindingId,
    selectedCaseId,
    caseDetail,
    caseError,
    sourceReference,
    invalidSelection,
    sourceRow,
    sourceError,
    selectStage,
    selectFinding,
    selectCase,
    selectSource,
    close,
    showFullProcess,
    recoverCurrentSelection,
  };
}

function updateStorySelection(kind?: StorySelectionKind, id?: string, contextFindingId?: string | null): void {
  const params = new URLSearchParams(window.location.search);
  for (const key of ["stage", "finding", "case", "source", "context_finding"]) params.delete(key);
  if (kind && id) params.set(kind, id);
  if ((kind === "case" || kind === "source") && contextFindingId) params.set("context_finding", contextFindingId);
  window.history.pushState({}, "", `${window.location.pathname}?${params.toString()}${window.location.hash}`);
  window.dispatchEvent(new PopStateEvent("popstate"));
}
