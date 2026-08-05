import { Background, Controls, ReactFlow } from "@xyflow/react";
import { useEffect, useMemo, useState } from "react";
import { Layers, ListChecks, RotateCcw, Route, TriangleAlert } from "lucide-react";
import { adaptProcessMap } from "../../adapters/processMapAdapter";
import { formatSeconds } from "../../adapters/profileAdapter";
import { getCaseDetail } from "../../api/cases";
import { clearFindingReview, getJourney, remeasureFinding, saveFindingReview } from "../../api/journeys";
import { getProcessMap, getSourceRow, listLogs } from "../../api/logs";
import { submitRuntimeQuery } from "../../api/runtime";
import { getRunEvents } from "../../api/runs";
import { getVariants } from "../../api/variants";
import { useRunPolling } from "../../hooks/useRunPolling";
import { localeTag, tr } from "../../locale";
import type { CaseDetailResponse, FindingRemeasureResponse, FindingReviewRecord, FindingReviewRequest, LogUploadResponse, ProcessMapMetric, ProcessMapResponse, RunEvent, SourceRowResponse, VariantListResponse } from "../../types/api";
import { edgeTypes, nodeTypes } from "../../workbench/WorkbenchUi";
import type { ProcessStoryViewModel } from "./adapter";

export type ProcessStoryDisplayState = "ready" | "loading" | "empty" | "degraded" | "failed";

type ProcessStoryViewProps = {
  story?: ProcessStoryViewModel;
  state?: ProcessStoryDisplayState;
  errorMessage?: string;
  onRetry?: () => void;
  loadingMessage?: string;
  priorityLoading?: boolean;
};

function StoryMessage({ title, children, tone = "neutral", action }: { title: string; children: React.ReactNode; tone?: "neutral" | "danger"; action?: React.ReactNode }) {
  return (
    <section className={`process-story-message ${tone}`} aria-live={tone === "danger" ? "assertive" : "polite"}>
      <h2>{title}</h2>
      <p>{children}</p>
      {action}
    </section>
  );
}

function StoryError({ message }: { message: string }) {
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

type EvidenceRef = ProcessStoryViewModel["findings"][number]["evidenceRefs"][number];

function sourceReferenceKey(reference: EvidenceRef): string {
  return `${reference.source_log_id ?? ""}:${reference.source_row_number ?? ""}`;
}

function formatStoryDate(value: string | null): string {
  if (!value) return tr("Unavailable", "Nicht verfügbar");
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString(localeTag(), { dateStyle: "medium" });
}

type StorySelectionKind = "stage" | "finding" | "case" | "source";

function updateStorySelection(kind?: StorySelectionKind, id?: string, contextFindingId?: string | null): void {
  const params = new URLSearchParams(window.location.search);
  for (const key of ["stage", "finding", "case", "source", "context_finding"]) params.delete(key);
  if (kind && id) params.set(kind, id);
  if ((kind === "case" || kind === "source") && contextFindingId) params.set("context_finding", contextFindingId);
  window.history.pushState({}, "", `${window.location.pathname}?${params.toString()}${window.location.hash}`);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

type ConversationMessage = {
  role: "user" | "assistant";
  text: string;
  runId?: string;
};

type AskPhase = "Plan" | "Evidence" | "Answer";

const emptyReviewDraft: FindingReviewRequest = {
  status: "new",
  note: "",
  next_check: "",
  review_after: "",
  expected_direction: "unknown",
  user_confirmed_target: null,
};

function hasCompletedActivity(events: RunEvent[], activities: string[]): boolean {
  return events.some((event) => event.status === "completed" && activities.includes(event.activity));
}

function phaseStatus(phase: AskPhase, events: RunEvent[], lifecycleStatus?: string, runtimeStatus?: string | null): "waiting" | "active" | "complete" | "failed" {
  const activities = phase === "Plan"
    ? ["Full MCP-backed flow started"]
    : phase === "Evidence"
      ? ["MCP tool called", "MCP evidence collection completed", "RAG policy retrieved"]
      : ["Initial answer extracted", "Final answer composer completed", "Runtime completed"];
  if (runtimeStatus === "failed" || lifecycleStatus === "failed") return phase === "Answer" ? "failed" : "waiting";
  if (hasCompletedActivity(events, activities)) return "complete";
  if (lifecycleStatus === "completed") return "complete";
  if (lifecycleStatus === "running" && phase === "Plan" && events.length === 0) return "active";
  return "waiting";
}

export function ProcessStoryView({ story, state = "ready", errorMessage, onRetry, loadingMessage, priorityLoading = false }: ProcessStoryViewProps) {
  const [selectedStageId, setSelectedStageId] = useState<string | null>(null);
  const [selectedFindingId, setSelectedFindingId] = useState<string | null>(null);
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);
  const [caseDetail, setCaseDetail] = useState<CaseDetailResponse | null>(null);
  const [caseError, setCaseError] = useState("");
  const [sourceReference, setSourceReference] = useState<EvidenceRef | null>(null);
  const [invalidSelection, setInvalidSelection] = useState(false);
  const [sourceRow, setSourceRow] = useState<SourceRowResponse | null>(null);
  const [sourceError, setSourceError] = useState("");
  const [question, setQuestion] = useState("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [conversation, setConversation] = useState<ConversationMessage[]>([]);
  const [runtimeRunId, setRuntimeRunId] = useState<string | null>(null);
  const [runtimeEvents, setRuntimeEvents] = useState<RunEvent[]>([]);
  const [runtimeError, setRuntimeError] = useState("");
  const [processMap, setProcessMap] = useState<ProcessMapResponse | null>(null);
  const [variants, setVariants] = useState<VariantListResponse | null>(null);
  const [processMapMetric, setProcessMapMetric] = useState<ProcessMapMetric>("frequency");
  const [mapError, setMapError] = useState("");
  const [affectedCaseLimit, setAffectedCaseLimit] = useState(5);
  const [findingReviews, setFindingReviews] = useState<Record<string, FindingReviewRecord>>({});
  const [reviewDraft, setReviewDraft] = useState<FindingReviewRequest>(emptyReviewDraft);
  const [reviewState, setReviewState] = useState<"idle" | "loading" | "saving" | "error">("idle");
  const [reviewError, setReviewError] = useState("");
  const [followupLogs, setFollowupLogs] = useState<LogUploadResponse[]>([]);
  const [followupLogId, setFollowupLogId] = useState("");
  const [remeasurement, setRemeasurement] = useState<FindingRemeasureResponse | null>(null);
  const [remeasureState, setRemeasureState] = useState<"idle" | "loading" | "error">("idle");
  const [remeasureError, setRemeasureError] = useState("");
  const polledRun = useRunPolling(runtimeRunId);

  useEffect(() => {
    if (!story || story.journeyId.startsWith("log:")) {
      setFindingReviews({});
      return;
    }
    let current = true;
    setReviewState("loading");
    setReviewError("");
    getJourney(story.journeyId)
      .then((journey) => {
        if (!current) return;
        setFindingReviews(journey.finding_reviews ?? {});
        setReviewState("idle");
      })
      .catch((error: unknown) => {
        if (!current) return;
        setReviewState("error");
        setReviewError(error instanceof Error ? error.message : "Saved reviews could not be loaded.");
      });
    return () => { current = false; };
  }, [story?.journeyId]);

  useEffect(() => {
    const review = selectedFindingId ? findingReviews[selectedFindingId] : undefined;
    setReviewDraft(review ? {
      status: review.status,
      note: review.note,
      next_check: review.next_check,
      review_after: review.review_after,
      expected_direction: review.expected_direction,
      user_confirmed_target: review.user_confirmed_target ?? null,
    } : emptyReviewDraft);
    setReviewError("");
  }, [findingReviews, selectedFindingId]);

  useEffect(() => {
    setRemeasurement(null);
    setRemeasureError("");
    setFollowupLogId("");
    if (!story || !selectedFindingId || !findingReviews[selectedFindingId]) return;
    let current = true;
    listLogs(100).then((logs) => {
      if (!current) return;
      setFollowupLogs(logs.filter((log) => log.log_id !== story.generatedLogId && log.transformation_type === "journey_event_log"));
    }).catch((error: unknown) => {
      if (!current) return;
      setRemeasureError(error instanceof Error ? error.message : "Later data could not be listed.");
    });
    return () => { current = false; };
  }, [story?.generatedLogId, selectedFindingId, findingReviews]);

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
        ? requestedFinding && sourceFindings.includes(requestedFinding)
          ? requestedFinding
          : !contextFindingId && sourceFindings.length === 1 ? sourceFindings[0] : null
        : caseId
          ? requestedFinding && caseFindings.includes(requestedFinding)
            ? requestedFinding
            : !contextFindingId && caseFindings.length === 1 ? caseFindings[0] : null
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
  }, [story?.journeyId]);

  useEffect(() => {
    const anchor = window.location.hash.slice(1);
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
    if (!story) return;
    let current = true;
    setProcessMap(null);
    setMapError("");
    getProcessMap(story.generatedLogId, processMapMetric)
      .then((map) => { if (current) setProcessMap(map); })
      .catch((error: unknown) => {
        if (current) setMapError(error instanceof Error ? error.message : "The process map could not be loaded.");
      });
    return () => { current = false; };
  }, [processMapMetric, story?.generatedLogId]);

  useEffect(() => {
    if (!story) return;
    let current = true;
    getVariants(story.generatedLogId, 50)
      .then((response) => { if (current) setVariants(response); })
      .catch(() => { if (current) setVariants(null); });
    return () => { current = false; };
  }, [story?.generatedLogId]);

  useEffect(() => {
    if (!runtimeRunId) {
      setRuntimeEvents([]);
      return;
    }

    let current = true;
    getRunEvents(runtimeRunId)
      .then((response) => { if (current) setRuntimeEvents(response.events); })
      .catch((error: unknown) => {
        if (current) setRuntimeError(error instanceof Error ? error.message : "Run events could not be loaded.");
      });
    return () => { current = false; };
  }, [polledRun.run, runtimeRunId]);

  useEffect(() => {
    const run = polledRun.run;
    if (!run || run.run_id !== runtimeRunId || (run.lifecycle_status !== "completed" && run.lifecycle_status !== "failed")) return;
    const text = run.answer ?? run.error?.message ?? "The analysis finished without an answer.";
    setConversation((messages) => messages.some((message) => message.role === "assistant" && message.runId === run.run_id)
      ? messages
      : [...messages, { role: "assistant", text, runId: run.run_id }]);
  }, [polledRun.run, runtimeRunId]);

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

  const visibleEvidence = useMemo(() => {
    const activeFinding = story?.findings.find((finding) => finding.findingId === selectedFindingId);
    if (!activeFinding) return [];
    const matchingCaseReferences = selectedCaseId
      ? activeFinding.evidenceRefs.filter((reference) => reference.case_id === selectedCaseId)
      : [];
    return matchingCaseReferences.length > 0 ? matchingCaseReferences : activeFinding.evidenceRefs;
  }, [selectedCaseId, selectedFindingId, story]);

  const activeFindingForMap = story?.findings.find((finding) => finding.findingId === selectedFindingId) ?? null;
  const focusedStageLabels = activeFindingForMap?.stageIds
    .map((stageId) => story?.stages.find((stage) => stage.stageId === stageId)?.label)
    .filter((label): label is string => Boolean(label)) ?? [];
  const mapView = useMemo(
    () => adaptProcessMap(processMap, processMapMetric, 5, variants, focusedStageLabels),
    [focusedStageLabels.join("|"), processMap, processMapMetric, variants, localeTag()],
  );
  const storyMapNodes = useMemo(() => {
    const stages = [...(story?.stages ?? [])].sort((left, right) => left.position - right.position);
    return mapView.nodes.map((node) => {
      const stage = stages.find((item) => item.label === node.data.label);
      if (!stage) return node;
      return {
        ...node,
        data: {
          ...node.data,
          onSelect: () => {
            updateStorySelection("stage", stage.stageId);
            setSelectedStageId(stage.stageId);
            setSelectedFindingId(null);
            setSelectedCaseId(null);
            setSourceReference(null);
          },
        },
      };
    });
  }, [mapView.nodes, story?.stages]);
  const focusedMapNodes = mapView.nodes.filter((node) => node.data.isHighlighted).map((node) => ({ id: node.id }));

  useEffect(() => {
    if (activeFindingForMap) {
      setProcessMapMetric(activeFindingForMap.findingType === "long_wait" ? "performance" : "frequency");
    }
  }, [activeFindingForMap?.findingId]);

  if (state === "loading") {
    return (
      <section className="process-story" aria-busy="true" aria-label="Building your process story">
        <p className="eyebrow">{tr("Current process", "Aktueller Prozess")}</p>
        <div className="process-story-skeleton title" />
        {loadingMessage && <p className="process-story-loading-copy">{loadingMessage}</p>}
        <p className="process-story-loading-copy">{tr("Finding the work sequence and checking timing.", "Arbeitsablauf und Zeitangaben werden geprüft.")}</p>
        <div className="process-story-path process-story-skeletons" aria-hidden="true">
          {[1, 2, 3, 4].map((item) => <span className="process-story-skeleton stage" key={item} />)}
        </div>
      </section>
    );
  }

  if (state === "failed") {
    return (
      <StoryMessage
        action={(
          <>
            {errorMessage && (
              <details className="process-story-error-details">
                <summary>{tr("Details", "Details")}</summary>
                <p>{errorMessage}</p>
              </details>
            )}
            {onRetry && <button onClick={onRetry} type="button">{tr("Try again", "Erneut versuchen")}</button>}
          </>
        )}
        title={tr("Traceory could not build this process story", "Traceory konnte diese Prozessübersicht nicht erstellen")}
        tone="danger"
      >
        {tr("Check the selected files or column mapping, then try again.", "Prüfen Sie die ausgewählten Dateien oder Spalten und versuchen Sie es erneut.")}
      </StoryMessage>
    );
  }

  if (state === "empty" || !story) {
    return <StoryMessage title={tr("No process found", "Kein Prozess gefunden")}>{tr("Check the selected columns or choose another file.", "Prüfen Sie die ausgewählten Spalten oder wählen Sie eine andere Datei.")}</StoryMessage>;
  }

  const priorityFinding = story.findings.find((finding) => finding.findingId === story.priorityFindingId) ?? story.findings[0];
  const businessName = story.title.replace(/ process story$/i, "");
  const localizedStoryTitle = tr(businessName, businessName);
  const analysisPeriod = story.scope.startAt || story.scope.endAt
    ? `${formatStoryDate(story.scope.startAt)} – ${formatStoryDate(story.scope.endAt)}`
    : tr("Dates unavailable", "Zeitraum nicht verfügbar");
  const trustState = state === "degraded"
    ? tr("Review with care", "Mit Sorgfalt prüfen")
    : story.perspective.confirmedByUser
      ? tr("Confirmed setup", "Bestätigte Zuordnung")
      : tr("Mapped file ready", "Zugeordnete Datei bereit");
  const highlightedFindings = [
    ...(priorityFinding ? [priorityFinding] : []),
    ...story.findings.filter((finding) => finding.findingId !== priorityFinding?.findingId),
  ].slice(0, 3);
  const orderedStages = [...story.stages].sort((left, right) => left.position - right.position);
  const stagesById = new Map(orderedStages.map((stage) => [stage.stageId, stage]));
  const primaryStages = story.primaryPathStageIds
    .map((stageId) => stagesById.get(stageId))
    .filter((stage): stage is ProcessStoryViewModel["stages"][number] => Boolean(stage));
  const hasPrimaryPath = primaryStages.length > 0;
  const selectedStage = stagesById.get(selectedStageId ?? "") ?? null;
  const selectedFinding = story.findings.find((finding) => finding.findingId === selectedFindingId) ?? null;
  const selectedReview = selectedFinding ? findingReviews[selectedFinding.findingId] : undefined;
  const reviewIsStale = Boolean(selectedReview && selectedReview.finding_algorithm_version !== story.findingAlgorithmVersion);
  const missingFindingReviews = Object.values(findingReviews).filter(
    (review) => !story.findings.some((finding) => finding.findingId === review.finding_id),
  );
  const visibleAffectedCaseIds = selectedFinding
    ? [...new Set([
        ...(selectedCaseId && selectedFinding.affectedCaseIds.includes(selectedCaseId) ? [selectedCaseId] : []),
        ...selectedFinding.affectedCaseIds.slice(0, affectedCaseLimit),
      ])]
    : [];
  const relatedFindings = selectedStage
    ? story.findings.filter((finding) => finding.stageIds.includes(selectedStage.stageId))
    : story.findings;
  const incomingTransitions = selectedStage
    ? story.transitions.filter((transition) => transition.targetStageId === selectedStage.stageId)
    : [];
  const outgoingTransitions = selectedStage
    ? story.transitions.filter((transition) => transition.sourceStageId === selectedStage.stageId)
    : [];

  function findingDestinationHref(screen: "map" | "cases", finding: NonNullable<typeof selectedFinding>): string {
    const params = new URLSearchParams({
      experience: "workbench",
      screen,
      log_id: story!.generatedLogId,
      finding: finding.findingId,
      from_story: "1",
      priority_source: story!.priority.source,
    });
    if (!story!.journeyId.startsWith("log:")) params.set("journey", story!.journeyId);
    if (screen === "map") params.set("metric", finding.findingType === "long_wait" ? "performance" : "frequency");
    return `/?${params.toString()}`;
  }

  function selectStage(stageId: string) {
    updateStorySelection("stage", stageId);
    setSelectedStageId(stageId);
    setSelectedFindingId(null);
    setSelectedCaseId(null);
    setSourceReference(null);
  }

  function selectFinding(findingId: string) {
    const finding = story!.findings.find((item) => item.findingId === findingId);
    updateStorySelection("finding", findingId);
    setSelectedFindingId(findingId);
    setSelectedStageId(finding?.stageIds[0] ?? null);
    setSelectedCaseId(null);
    setSourceReference(null);
    setAffectedCaseLimit(5);
    if (window.matchMedia("(max-width: 1099px)").matches) {
      window.requestAnimationFrame(() => document.querySelector(".process-story-flow")?.scrollIntoView({ behavior: "smooth", block: "start" }));
    }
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

  function closeSelection(kind: StorySelectionKind) {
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

  function updateReviewTarget(field: "value" | "unit" | "evidence_reference", value: string) {
    setReviewDraft((draft) => ({
      ...draft,
      user_confirmed_target: {
        value: draft.user_confirmed_target?.value ?? "",
        unit: draft.user_confirmed_target?.unit ?? "",
        evidence_reference: draft.user_confirmed_target?.evidence_reference ?? "",
        [field]: value,
      },
    }));
  }

  async function persistReview() {
    if (!story || !selectedFinding || story.journeyId.startsWith("log:") || !reviewDraft.next_check.trim() || !reviewDraft.review_after) return;
    const journeyId = story.journeyId;
    const findingId = selectedFinding.findingId;
    const target = reviewDraft.user_confirmed_target;
    if (target && (Boolean(target.value.trim()) !== Boolean(target.unit.trim()))) {
      setReviewError(tr("Enter both a target value and unit, or leave both empty.", "Geben Sie Zielwert und Einheit ein oder lassen Sie beide Felder leer."));
      return;
    }
    setReviewState("saving");
    setReviewError("");
    try {
      const journey = await saveFindingReview(journeyId, findingId, {
        ...reviewDraft,
        priority_source_hint: story.priority.source,
        note: reviewDraft.note.trim(),
        next_check: reviewDraft.next_check.trim(),
        user_confirmed_target: target?.value.trim() && target.unit.trim() ? {
          value: target.value.trim(),
          unit: target.unit.trim(),
          evidence_reference: target.evidence_reference?.trim() || null,
        } : null,
      });
      setFindingReviews(journey.finding_reviews ?? {});
      setReviewState("idle");
    } catch (error) {
      setReviewState("error");
      setReviewError(error instanceof Error ? error.message : "This review could not be saved.");
    }
  }

  async function removeReview() {
    if (!story || !selectedFinding || story.journeyId.startsWith("log:")) return;
    const journeyId = story.journeyId;
    const findingId = selectedFinding.findingId;
    setReviewState("saving");
    setReviewError("");
    try {
      const journey = await clearFindingReview(journeyId, findingId);
      setFindingReviews(journey.finding_reviews ?? {});
      setReviewState("idle");
    } catch (error) {
      setReviewState("error");
      setReviewError(error instanceof Error ? error.message : "This review could not be cleared.");
    }
  }

  async function compareWithLaterData() {
    if (!story || !selectedFinding || !followupLogId || story.journeyId.startsWith("log:")) return;
    setRemeasureState("loading");
    setRemeasureError("");
    try {
      setRemeasurement(await remeasureFinding(story.journeyId, selectedFinding.findingId, followupLogId));
      setRemeasureState("idle");
    } catch (error) {
      setRemeasureState("error");
      setRemeasureError(error instanceof Error ? error.message : "The later data could not be compared.");
    }
  }

  function formatMeasure(value: number | null, unit: "seconds" | "share"): string {
    if (value == null) return tr("Unavailable", "Nicht verfügbar");
    return unit === "seconds" ? formatSeconds(value) : `${(value * 100).toLocaleString(localeTag(), { maximumFractionDigits: 1 })}%`;
  }

  async function askAboutSelection() {
    const trimmedQuestion = question.trim();
    if (!story || !trimmedQuestion || isRunning) return;
    setRuntimeError("");
    setRuntimeEvents([]);
    setConversation((messages) => [...messages, { role: "user", text: trimmedQuestion }]);
    setQuestion("");
    try {
      const submitted = await submitRuntimeQuery(
        story.generatedLogId,
        trimmedQuestion,
        conversationId,
        {},
        {
          journeyId: story.journeyId,
          activeStageId: selectedStageId,
          activeFindingId: selectedFindingId,
          activeCaseId: selectedCaseId,
        },
      );
      setConversationId(submitted.conversation_id ?? conversationId);
      setRuntimeRunId(submitted.run_id);
    } catch (error) {
      setRuntimeError(error instanceof Error ? error.message : "Traceory could not start this question.");
    }
  }

  const run = polledRun.run?.run_id === runtimeRunId ? polledRun.run : null;
  const isRunning = Boolean(runtimeRunId && (!run || (run.lifecycle_status !== "completed" && run.lifecycle_status !== "failed")));
  const phases: AskPhase[] = ["Plan", "Evidence", "Answer"];
  const suggestedQuestions = selectedFinding
    ? [tr("Why are these items affected?", "Warum sind diese Vorgänge betroffen?"), tr("What should I check first?", "Was sollte ich zuerst prüfen?")]
    : selectedStage
      ? [tr("What happens at this step?", "Was passiert in diesem Schritt?"), tr("What should I check here?", "Was sollte ich hier prüfen?")]
      : [tr("Where does work wait longest?", "Wo wartet die Arbeit am längsten?"), tr("What repeats most?", "Was wiederholt sich am häufigsten?")];
  const reviewPriorityLabel = selectedReview?.priority_source === "ai"
    ? tr("AI prioritized", "Von KI priorisiert")
    : selectedReview?.priority_source === "deterministic_fallback"
      ? tr("Deterministic fallback", "Deterministische Auswahl")
      : tr("Alternative finding", "Alternativer Hinweis");
  const reviewComparison = selectedFinding?.comparison
    ? `${tr("Typical", "Typisch")}: ${formatSeconds(selectedFinding.comparison.typicalMedianWaitingSeconds)} / ${tr("Flagged", "Markiert")}: ${formatSeconds(selectedFinding.comparison.flaggedMedianWaitingSeconds)}`
    : tr("No comparison is available for this finding.", "Für diesen Hinweis ist kein Vergleich verfügbar.");
  const reviewSummaryText = selectedFinding && selectedReview ? [
    "Traceory Review summary",
    `${tr("Process", "Prozess")}: ${localizedStoryTitle}`,
    `${tr("Analysis period", "Analysezeitraum")}: ${analysisPeriod}`,
    `${tr("Finding", "Hinweis")}: ${tr(selectedFinding.title, selectedFinding.titleDe ?? selectedFinding.title)}`,
    `${tr("Priority source", "Prioritätsquelle")}: ${reviewPriorityLabel}`,
    `${tr("Comparison", "Vergleich")}: ${reviewComparison}`,
    `${tr("Affected items", "Betroffene Vorgänge")}: ${selectedFinding.affectedCaseCount.toLocaleString(localeTag())}`,
    `${tr("Representative evidence", "Repräsentativer Nachweis")}: ${selectedFinding.evidenceRefs[0]?.label ?? tr("Unavailable", "Nicht verfügbar")}`,
    `${tr("User note", "Nutzernotiz")}: ${selectedReview.note || tr("None", "Keine")}`,
    `${tr("Next check", "Nächste Prüfung")}: ${selectedReview.next_check}`,
    `${tr("Review after", "Erneut prüfen ab")}: ${selectedReview.review_after}`,
    `${tr("Status", "Status")}: ${selectedReview.status}`,
    `${tr("Expected direction", "Erwartete Richtung")}: ${selectedReview.expected_direction}`,
    ...(selectedReview.user_confirmed_target ? [`${tr("User-confirmed target", "Nutzerbestätigtes Ziel")}: ${selectedReview.user_confirmed_target.value} ${selectedReview.user_confirmed_target.unit}${selectedReview.user_confirmed_target.evidence_reference ? ` (${selectedReview.user_confirmed_target.evidence_reference})` : ""}`] : []),
    `${tr("Baseline", "Ausgangswert")}: ${selectedReview.baseline.metric_reference}; ${selectedReview.baseline.case_count.toLocaleString(localeTag())} ${tr("items", "Vorgänge")}`,
    `${tr("Limitations", "Einschränkungen")}: ${selectedFinding.limitations.join("; ") || tr("None recorded", "Keine erfasst")}`,
    `${tr("Algorithm version", "Algorithmusversion")}: ${selectedReview.finding_algorithm_version}`,
  ].join("\n") : "";
  const reviewExportHref = reviewSummaryText
    ? `data:text/plain;charset=utf-8,${encodeURIComponent(reviewSummaryText)}`
    : "";
  const askPanel = (
    <section className="process-story-ask" id="process-story-ask" aria-labelledby="process-story-ask-title">
      <div>
        <p className="eyebrow">{tr("Ask Traceory", "Traceory fragen")} <kbd className="process-story-shortcut" title={tr("Keyboard shortcut", "Tastenkürzel")}>/</kbd></p>
        <h2 id="process-story-ask-title">{selectedFinding ? tr("Ask about this finding", "Fragen zu diesem Befund") : tr("Ask about this process", "Fragen zu diesem Prozess stellen")}</h2>
        <p>{tr("Traceory uses the current process selection and its source-backed evidence.", "Traceory verwendet die aktuelle Prozessauswahl und die zugehörigen Quelldaten.")}</p>
      </div>
      <div className="process-story-suggested-questions" aria-label={tr("Suggested questions", "Vorgeschlagene Fragen")}>
        {suggestedQuestions.map((suggestion) => <button className="ghost" key={suggestion} onClick={() => setQuestion(suggestion)} type="button">{suggestion}</button>)}
      </div>
      {conversation.length > 0 && (
        <div className="process-story-conversation" aria-live="polite">
          {conversation.map((message, index) => (
            <article className={`process-story-message-bubble ${message.role}`} key={`${message.role}-${message.runId ?? index}`}>
              <strong>{message.role === "user" ? tr("You", "Sie") : "Traceory"}</strong>
              <p>{message.text}</p>
            </article>
          ))}
        </div>
      )}
      {runtimeRunId && (
        <div className="process-story-run-progress" aria-live="polite" aria-label="Analysis progress">
          {phases.map((phase) => {
            const status = phaseStatus(phase, runtimeEvents, run?.lifecycle_status, run?.runtime_status);
            return <span aria-label={`${phase}: ${status}`} className={status} key={phase} title={`${phase}: ${status}`}>{phase}</span>;
          })}
        </div>
      )}
      {runtimeError && <StoryError message={runtimeError} />}
      {polledRun.error && <StoryError message={polledRun.error} />}
      <div className="process-story-ask-form">
        <label className="sr-only" htmlFor="process-story-question">{tr("Question about this process", "Frage zu diesem Prozess")}</label>
        <textarea
          aria-keyshortcuts="/"
          id="process-story-question"
          onChange={(event) => setQuestion(event.target.value)}
          placeholder={tr("Ask what is slowing this process down, what repeats, or what to improve first.", "Fragen Sie, was den Prozess verlangsamt, was sich wiederholt oder was zuerst verbessert werden sollte.")}
          value={question}
        />
        <button disabled={!question.trim() || isRunning} onClick={() => void askAboutSelection()} type="button">
          {isRunning ? tr("Analyzing…", "Analyse läuft…") : tr("Ask Traceory", "Traceory fragen")}
        </button>
      </div>
    </section>
  );

  return (
    <section className="process-story" aria-label={localizedStoryTitle}>
      <header className="process-story-header">
        <div>
          <p className="eyebrow">{tr("Process story", "Prozessübersicht")}</p>
          <h1>{localizedStoryTitle}</h1>
          <p>{tr(story.summary, `${orderedStages.length} Schritte wurden in ${story.scope.caseCount.toLocaleString(localeTag())} Vorgängen beobachtet.`)}</p>
        </div>
      </header>

      {invalidSelection && (
        <StoryMessage
          action={<button onClick={showFullProcess} type="button">{tr("Show the current process", "Aktuellen Prozess anzeigen")}</button>}
          title={tr("This saved link no longer matches this process", "Dieser gespeicherte Link passt nicht mehr zu diesem Prozess")}
          tone="danger"
        >
          {tr("The selected issue or item may have changed or been removed. Clear the old selection to continue with the current evidence.", "Der ausgewählte Hinweis oder Vorgang wurde möglicherweise geändert oder entfernt. Entfernen Sie die alte Auswahl, um mit den aktuellen Nachweisen fortzufahren.")}
        </StoryMessage>
      )}

      <section className="process-story-scope-strip" aria-label={tr("Analysis scope", "Analyseumfang")}>
        <span><Layers aria-hidden="true" /> <strong>{tr("Work", "Arbeit")}:</strong> {localizedStoryTitle}</span>
        <span><ListChecks aria-hidden="true" /> <strong>{tr("Period", "Zeitraum")}:</strong> {analysisPeriod}</span>
        <span><Route aria-hidden="true" /> <strong>{tr("Data trust", "Datenstatus")}:</strong> {trustState}</span>
      </section>

      <section className="process-story-findings" aria-labelledby="process-story-findings-title">
        <header>
          <div>
            <h2 id="process-story-findings-title">{tr("Signals worth checking", "Prüfenswerte Hinweise")}</h2>
            <p>{tr("Traceory checks unusual waits and repeated or returning steps.", "Traceory prüft ungewöhnliche Wartezeiten sowie wiederholte oder zurückkehrende Schritte.")}</p>
          </div>
        </header>
        {highlightedFindings.length > 0 ? (
          <div className="process-story-finding-grid">
            {highlightedFindings.map((finding, index) => (
              <article
                className={`${index === 0 ? "primary" : ""}${selectedFindingId === finding.findingId ? " selected" : ""}`.trim()}
                data-selected={selectedFindingId === finding.findingId || undefined}
                key={finding.findingId}
              >
                <span>{index === 0 && <TriangleAlert aria-hidden="true" />}{index === 0
                  ? story.priority.source === "ai"
                    ? tr("AI prioritized · Review first", "Von KI priorisiert · Zuerst prüfen")
                    : tr("Deterministic fallback · Review first", "Deterministische Auswahl · Zuerst prüfen")
                  : tr(`Check ${index + 1}`, `Prüfung ${index + 1}`)}</span>
                <h3>{tr(finding.title, finding.titleDe ?? finding.title)}</h3>
                <p>{tr(finding.observedFact, finding.observedFactDe ?? finding.observedFact)}</p>
                {index === 0 && priorityLoading && (
                  <p className="process-story-priority-status" role="status">
                    {tr("AI is comparing the evidence-backed signals…", "Die KI vergleicht die belegten Hinweise…")}
                  </p>
                )}
                {index === 0 && !priorityLoading && story.priority.reason && (
                  <p className="process-story-priority-reason">
                    {story.priority.source === "ai" && <strong>{tr("AI explanation: ", "KI-Erklärung: ")}</strong>}
                    {story.priority.source === "ai"
                      ? story.priority.reason
                      : tr(
                          "This signal ranks highest using affected items, magnitude, and evidence confidence.",
                          "Dieser Hinweis steht anhand betroffener Vorgänge, Ausmaß und Belegqualität an erster Stelle.",
                        )}
                  </p>
                )}
                {index === 0 && !priorityLoading && ["failed", "invalid"].includes(story.priority.status) && onRetry && (
                  <button className="ghost" onClick={onRetry} type="button">
                    {tr("Retry AI priority", "KI-Priorisierung erneut versuchen")}
                  </button>
                )}
                <button data-tour={index === 0 ? "primary-finding" : undefined} onClick={() => selectFinding(finding.findingId)} type="button">
                  {selectedFindingId === finding.findingId ? tr("Currently viewing", "Wird gerade angezeigt") : tr("View on process map", "Auf der Prozesskarte anzeigen")}
                </button>
              </article>
            ))}
          </div>
        ) : (
          <p>{tr("No unusual wait or repeated/returning step met the evidence rules. You can still inspect the process map.", "Keine ungewöhnliche Wartezeit und kein wiederholter oder zurückkehrender Schritt erfüllte die Belegregeln. Sie können die Prozesskarte trotzdem prüfen.")}</p>
        )}
      </section>

      <section className={`process-story-flow${selectedFinding ? " has-selection" : ""}`} aria-labelledby="process-story-flow-title">
        <header className="process-story-flow-header">
          <div>
            <p className="eyebrow">{tr("Process flow", "Prozessablauf")}</p>
            <h2 id="process-story-flow-title">{tr("How the work actually moves", "Wie die Arbeit tatsächlich abläuft")}</h2>
            {selectedFinding && (
              <button className="ghost process-story-show-all" onClick={showFullProcess} type="button">
                <RotateCcw aria-hidden="true" />
                {tr("Show full process", "Gesamten Prozess anzeigen")}
              </button>
            )}
          </div>
          <div className="process-story-map-controls" aria-label={tr("Process map controls", "Steuerung der Prozesskarte")}>
            <div className="segmented">
              <button aria-pressed={processMapMetric === "frequency"} onClick={() => setProcessMapMetric("frequency")} type="button">{tr("Frequency", "Häufigkeit")}</button>
              <button aria-pressed={processMapMetric === "performance"} onClick={() => setProcessMapMetric("performance")} type="button">{tr("Waiting time", "Wartezeit")}</button>
            </div>
            <small>{selectedFinding
              ? tr("The selected signal is highlighted; other connections are muted.", "Der ausgewählte Hinweis ist hervorgehoben; andere Verbindungen sind gedämpft.")
              : tr("The map shows the most common routes. Select a signal to focus its connection.", "Die Karte zeigt die häufigsten Routen. Wählen Sie einen Hinweis, um seine Verbindung hervorzuheben.")}</small>
          </div>
        </header>
        <div className="process-story-map">
          {!processMap && !mapError && <p role="status">{tr("Building the process map…", "Prozesskarte wird erstellt…")}</p>}
          {mapView.nodes.length > 0 && (
            <ReactFlow
              edges={mapView.flowEdges}
              edgesFocusable={false}
              edgeTypes={edgeTypes}
              fitView
              fitViewOptions={{
                maxZoom: 1.25,
                minZoom: 0.08,
                nodes: focusedMapNodes.length > 1 ? focusedMapNodes : undefined,
                padding: selectedFinding ? 0.16 : 0.08,
              }}
              key={`${processMapMetric}-${selectedFindingId ?? "all"}-${mapView.nodes.length}-${mapView.flowEdges.length}`}
              minZoom={0.08}
              nodes={storyMapNodes}
              nodesConnectable={false}
              nodesDraggable={false}
              nodesFocusable={false}
              nodeTypes={nodeTypes}
              proOptions={{ hideAttribution: true }}
            >
              <Background />
              <Controls />
            </ReactFlow>
          )}
          {mapError && hasPrimaryPath && (
            <ol className="process-story-path" aria-label={tr("Representative process route", "Repräsentative Prozessroute")}>
              {primaryStages.map((stage) => <li key={stage.stageId}><button onClick={() => selectStage(stage.stageId)} type="button">{stage.label}</button></li>)}
            </ol>
          )}
          {mapError && !hasPrimaryPath && <StoryError message={mapError} />}
        </div>
      </section>
        {selectedFinding?.comparison && focusedStageLabels.length > 1 && (
          <section className="process-story-comparison" aria-label={tr("Typical and flagged item comparison", "Vergleich typischer und markierter Vorgänge")}>
            <div>
              <p className="eyebrow">{tr("Selected signal", "Ausgewählter Hinweis")}</p>
              <h3>{tr("Typical items compared with flagged items", "Typische und markierte Vorgänge im Vergleich")}</h3>
            </div>
            <div className="process-story-comparison-grid">
              <article>
                <span>{tr("Typical items", "Typische Vorgänge")}</span>
                <p className="process-story-comparison-metric"><strong>{formatSeconds(selectedFinding.comparison.typicalMedianWaitingSeconds)}</strong><span>{tr("Median wait", "Median der Wartezeit")}</span></p>
                <div className="process-story-mini-path"><b>{focusedStageLabels[0]}</b><i aria-hidden="true">→</i><b>{focusedStageLabels[1]}</b></div>
                <p className="process-story-comparison-count"><strong>{selectedFinding.comparison.typicalCaseCount.toLocaleString(localeTag())}</strong> {tr("items", "Vorgänge")}</p>
              </article>
              <article className="flagged">
                <span>{tr("Flagged items", "Markierte Vorgänge")}</span>
                <p className="process-story-comparison-metric"><strong>{formatSeconds(selectedFinding.comparison.flaggedMedianWaitingSeconds)}</strong><span>{tr("Median wait", "Median der Wartezeit")}</span></p>
                <div className="process-story-mini-path"><b>{focusedStageLabels[0]}</b><i aria-hidden="true">→</i><b>{focusedStageLabels[1]}</b></div>
                <p className="process-story-comparison-count"><strong>{selectedFinding.comparison.flaggedCaseCount.toLocaleString(localeTag())}</strong> {tr("items", "Vorgänge")}</p>
              </article>
            </div>
            <small>{tr(`Flagged means the wait crossed the ${formatSeconds(selectedFinding.comparison.reviewThresholdSeconds)} review threshold, not that a service target was missed.`, `Markiert bedeutet, dass die Wartezeit die Prüfschwelle von ${formatSeconds(selectedFinding.comparison.reviewThresholdSeconds)} überschritten hat, nicht dass ein Serviceziel verfehlt wurde.`)}</small>
          </section>
        )}

      {selectedStage && !selectedFinding && (
        <section className="process-story-panel" aria-labelledby="selected-stage-title">
          <div className="process-story-panel-header">
            <div>
              <p className="eyebrow">{tr("Selected stage", "Ausgewählter Schritt")}</p>
              <h2 id="selected-stage-title">{selectedStage.label}</h2>
            </div>
            <button className="ghost" onClick={() => closeSelection("stage")} type="button">{tr("Close", "Schließen")}</button>
          </div>
          <p>{selectedStage.caseCount.toLocaleString(localeTag())} {tr("items reached this step.", "Vorgänge erreichten diesen Schritt.")}</p>
          <div className="process-story-stage-connections">
            <div>
              <h3>{tr("Arrives from", "Kommt von")}</h3>
              {incomingTransitions.length > 0 ? incomingTransitions.map((transition) => (
                <p key={transition.transitionId}>
                  <strong>{stagesById.get(transition.sourceStageId)?.label ?? tr("Unknown step", "Unbekannter Schritt")}</strong>
                  <span>{transition.caseCount.toLocaleString(localeTag())} {tr("items", "Vorgänge")} · {tr("typical wait", "typische Wartezeit")} {formatSeconds(transition.medianWaitingSeconds)}</span>
                </p>
              )) : <p>{tr("No preceding step was observed.", "Kein vorheriger Schritt wurde beobachtet.")}</p>}
            </div>
            <div>
              <h3>{tr("Continues to", "Geht weiter zu")}</h3>
              {outgoingTransitions.length > 0 ? outgoingTransitions.map((transition) => (
                <p key={transition.transitionId}>
                  <strong>{stagesById.get(transition.targetStageId)?.label ?? tr("Unknown step", "Unbekannter Schritt")}</strong>
                  <span>{transition.caseCount.toLocaleString(localeTag())} {tr("items", "Vorgänge")} · {tr("typical wait", "typische Wartezeit")} {formatSeconds(transition.medianWaitingSeconds)}</span>
                </p>
              )) : <p>{tr("No following step was observed.", "Kein nachfolgender Schritt wurde beobachtet.")}</p>}
            </div>
          </div>
          {relatedFindings.length > 0 ? (
            <div className="process-story-list" aria-label="Related findings">
              {relatedFindings.map((finding) => (
                <button className="process-story-list-item" key={finding.findingId} onClick={() => selectFinding(finding.findingId)} type="button">
                  <strong>{tr(finding.title, finding.titleDe ?? finding.title)}</strong>
                  <span>{finding.affectedCaseCount.toLocaleString(localeTag())} {tr("affected items", "betroffene Vorgänge")}</span>
                </button>
              ))}
            </div>
          ) : <p>{tr("No evidence-backed finding is linked to this stage yet.", "Mit diesem Schritt ist noch kein belegter Befund verknüpft.")}</p>}
        </section>
      )}

      {selectedFinding && (
        <section className="process-story-panel" id="selected-finding" aria-labelledby="selected-finding-title">
          <div className="process-story-panel-header">
            <div>
              <p className="eyebrow">{tr("Finding evidence", "Nachweise zum Befund")}</p>
              <h2 id="selected-finding-title">{tr(selectedFinding.title, selectedFinding.titleDe ?? selectedFinding.title)}</h2>
            </div>
            <button className="ghost" onClick={() => closeSelection("finding")} type="button">{tr("Close", "Schließen")}</button>
          </div>
          <p>{tr(selectedFinding.observedFact, selectedFinding.observedFactDe ?? selectedFinding.observedFact)}</p>
          <p className="process-story-panel-note">{selectedFinding.findingType === "long_wait"
            ? tr("This is a review signal, not proof that a target was missed.", "Dies ist ein Prüfhinweis, kein Beweis für eine Zielverfehlung.")
            : tr("A repeated step may be expected. Check the affected items before changing the process.", "Ein wiederholter Schritt kann erwartet sein. Prüfen Sie die betroffenen Vorgänge vor einer Änderung.")}</p>
          {selectedFinding.limitations.length > 0 && (
            <details className="process-story-calculation">
              <summary>{tr("Calculation details", "Berechnungsdetails")}</summary>
              <ul>{selectedFinding.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}</ul>
            </details>
          )}

          <nav className="process-story-context-actions" aria-label={tr("Finding actions", "Aktionen zum Hinweis")}>
            <a className="button-link" href={findingDestinationHref("map", selectedFinding)}>{tr("Compare conditions", "Bedingungen vergleichen")}</a>
            <a className="button-link" data-tour="affected-items" href={findingDestinationHref("cases", selectedFinding)}>{tr(`View all ${selectedFinding.affectedCaseCount.toLocaleString(localeTag())} affected items`, `Alle ${selectedFinding.affectedCaseCount.toLocaleString(localeTag())} betroffenen Vorgänge anzeigen`)}</a>
            <a aria-keyshortcuts="/" className="button-link ghost" href="#process-story-ask">{tr("Ask about this finding", "Zu diesem Hinweis fragen")}</a>
          </nav>

          {!story.journeyId.startsWith("log:") && (
            <details className="process-story-review" key={selectedFinding.findingId} open={Boolean(selectedReview)}>
              <summary>{selectedReview ? tr("Review saved", "Prüfung gespeichert") : tr("Save for review", "Zur Prüfung speichern")}</summary>
              {reviewIsStale && (
                <p className="process-story-review-warning" role="alert">
                  {tr("The finding calculation changed since this review was saved. Your note is preserved; save again after checking the current evidence.", "Die Berechnung des Hinweises hat sich seit dem Speichern geändert. Ihre Notiz bleibt erhalten; speichern Sie nach Prüfung der aktuellen Nachweise erneut.")}
                </p>
              )}
              {reviewError && <StoryError message={reviewError} />}
              <form className="process-story-review-form" onSubmit={(event) => { event.preventDefault(); void persistReview(); }}>
                <label>
                  <span>{tr("Status", "Status")}</span>
                  <select value={reviewDraft.status} onChange={(event) => setReviewDraft((draft) => ({ ...draft, status: event.target.value as FindingReviewRequest["status"] }))}>
                    <option value="new">{tr("New", "Neu")}</option>
                    <option value="reviewing">{tr("Reviewing", "In Prüfung")}</option>
                    <option value="explained">{tr("Explained", "Erklärt")}</option>
                    <option value="improvement_candidate">{tr("Improvement candidate", "Verbesserungskandidat")}</option>
                  </select>
                </label>
                <label className="process-story-review-wide">
                  <span>{tr("Note", "Notiz")} <small>{tr("Your words", "Ihre Eingabe")}</small></span>
                  <textarea maxLength={2000} value={reviewDraft.note} onChange={(event) => setReviewDraft((draft) => ({ ...draft, note: event.target.value }))} />
                </label>
                <label className="process-story-review-wide">
                  <span>{tr("What will you check next?", "Was prüfen Sie als Nächstes?")}</span>
                  <input maxLength={500} required value={reviewDraft.next_check} onChange={(event) => setReviewDraft((draft) => ({ ...draft, next_check: event.target.value }))} />
                </label>
                <label>
                  <span>{tr("Review after", "Erneut prüfen ab")}</span>
                  <input required type="date" value={reviewDraft.review_after} onInput={(event) => {
                    const value = event.currentTarget.value;
                    setReviewDraft((draft) => ({ ...draft, review_after: value }));
                  }} />
                </label>
                <label>
                  <span>{tr("Expected direction", "Erwartete Richtung")}</span>
                  <select value={reviewDraft.expected_direction} onChange={(event) => setReviewDraft((draft) => ({ ...draft, expected_direction: event.target.value as FindingReviewRequest["expected_direction"] }))}>
                    <option value="unknown">{tr("Not confirmed", "Nicht bestätigt")}</option>
                    <option value="decrease">{tr("Decrease", "Sinken")}</option>
                    <option value="increase">{tr("Increase", "Steigen")}</option>
                    <option value="maintain">{tr("Maintain", "Beibehalten")}</option>
                  </select>
                </label>
                <details className="process-story-review-target process-story-review-wide">
                  <summary>{tr("Optional confirmed target", "Optional bestätigtes Ziel")}</summary>
                  <div>
                    <label><span>{tr("Value", "Wert")}</span><input value={reviewDraft.user_confirmed_target?.value ?? ""} onChange={(event) => updateReviewTarget("value", event.target.value)} /></label>
                    <label><span>{tr("Unit", "Einheit")}</span><input value={reviewDraft.user_confirmed_target?.unit ?? ""} onChange={(event) => updateReviewTarget("unit", event.target.value)} /></label>
                    <label><span>{tr("Evidence reference", "Nachweisreferenz")}</span><input value={reviewDraft.user_confirmed_target?.evidence_reference ?? ""} onChange={(event) => updateReviewTarget("evidence_reference", event.target.value)} /></label>
                  </div>
                </details>
                <div className="process-story-review-actions process-story-review-wide">
                  <button disabled={reviewState === "saving" || !reviewDraft.next_check.trim() || !reviewDraft.review_after} type="submit">{reviewState === "saving" ? tr("Saving…", "Speichern…") : tr("Save review", "Prüfung speichern")}</button>
                  {selectedReview && <button className="ghost" disabled={reviewState === "saving"} onClick={() => void removeReview()} type="button">{tr("Clear saved review", "Gespeicherte Prüfung löschen")}</button>}
                </div>
              </form>

              {selectedReview && (
                <article className="process-story-review-summary" aria-label={tr("Review summary", "Prüfzusammenfassung")}>
                  <p className="eyebrow">{tr("Review summary", "Prüfzusammenfassung")}</p>
                  <h3>{tr(selectedFinding.title, selectedFinding.titleDe ?? selectedFinding.title)}</h3>
                  <dl>
                    <div><dt>{tr("Priority source", "Prioritätsquelle")}</dt><dd>{reviewPriorityLabel}</dd></div>
                    <div><dt>{tr("Typical / flagged", "Typisch / markiert")}</dt><dd>{reviewComparison}</dd></div>
                    <div><dt>{tr("Affected", "Betroffen")}</dt><dd>{selectedFinding.affectedCaseCount.toLocaleString(localeTag())} {tr("items", "Vorgänge")}</dd></div>
                    <div><dt>{tr("Next check", "Nächste Prüfung")}</dt><dd>{selectedReview.next_check}</dd></div>
                    <div><dt>{tr("Review after", "Erneut prüfen ab")}</dt><dd>{selectedReview.review_after}</dd></div>
                    <div><dt>{tr("Status", "Status")}</dt><dd>{selectedReview.status}</dd></div>
                    <div><dt>{tr("Expected direction", "Erwartete Richtung")}</dt><dd>{selectedReview.expected_direction}</dd></div>
                    {selectedReview.user_confirmed_target && <div><dt>{tr("Confirmed target", "Bestätigtes Ziel")}</dt><dd>{selectedReview.user_confirmed_target.value} {selectedReview.user_confirmed_target.unit}</dd></div>}
                    <div><dt>{tr("Baseline", "Ausgangswert")}</dt><dd>{selectedReview.baseline.case_count.toLocaleString(localeTag())} {tr("items", "Vorgänge")} · {selectedReview.baseline.metric_reference}</dd></div>
                    <div><dt>{tr("Algorithm", "Algorithmus")}</dt><dd>{selectedReview.finding_algorithm_version}</dd></div>
                  </dl>
                  {selectedReview.note && <p><strong>{tr("User note", "Nutzernotiz")}:</strong> {selectedReview.note}</p>}
                  <p><strong>{tr("Representative evidence", "Repräsentativer Nachweis")}:</strong> {selectedFinding.evidenceRefs[0]?.label ?? tr("Unavailable", "Nicht verfügbar")}</p>
                  <p><strong>{tr("Limitations", "Einschränkungen")}:</strong> {selectedFinding.limitations.join("; ") || tr("None recorded", "Keine erfasst")}</p>
                  <div className="process-story-review-actions">
                    <a className="button-link ghost" download={`${selectedFinding.findingId}-review-summary.txt`} href={reviewExportHref}>{tr("Export review summary", "Prüfzusammenfassung exportieren")}</a>
                    <button className="ghost" onClick={() => window.print()} type="button">{tr("Print or save PDF", "Drucken oder als PDF speichern")}</button>
                  </div>
                </article>
              )}
              {selectedReview && (
                <details className="process-story-remeasure">
                  <summary>{tr("Compare with later data", "Mit späteren Daten vergleichen")}</summary>
                  <p>{tr("Choose a later generated process log. Traceory checks that the process and measure still match before showing a change.", "Wählen Sie ein später erzeugtes Prozessprotokoll. Traceory prüft vor der Anzeige einer Änderung, ob Prozess und Messwert weiterhin übereinstimmen.")}</p>
                  {remeasureError && <StoryError message={remeasureError} />}
                  {followupLogs.length > 0 ? (
                    <div className="process-story-remeasure-controls">
                      <label>
                        <span>{tr("Later data", "Spätere Daten")}</span>
                        <select value={followupLogId} onChange={(event) => { setFollowupLogId(event.target.value); setRemeasurement(null); }}>
                          <option value="">{tr("Choose a generated log", "Erzeugtes Protokoll wählen")}</option>
                          {followupLogs.map((log) => <option key={log.log_id} value={log.log_id}>{log.original_filename} · {formatStoryDate(log.created_at)}</option>)}
                        </select>
                      </label>
                      <button disabled={!followupLogId || remeasureState === "loading"} onClick={() => void compareWithLaterData()} type="button">
                        {remeasureState === "loading" ? tr("Checking…", "Prüfung läuft…") : tr("Check change", "Änderung prüfen")}
                      </button>
                    </div>
                  ) : <p>{tr("No other generated process log is available yet.", "Es ist noch kein weiteres erzeugtes Prozessprotokoll verfügbar.")}</p>}
                  {remeasurement && (
                    <article className={`process-story-remeasure-result ${remeasurement.status}`} aria-live="polite">
                      <h4>{remeasurement.status === "comparable"
                        ? tr(`The measure ${remeasurement.direction}.`, `Der Messwert hat sich ${remeasurement.direction === "increased" ? "erhöht" : remeasurement.direction === "decreased" ? "verringert" : "nicht verändert"}.`)
                        : remeasurement.status === "missing"
                          ? tr("The same signal was not found.", "Derselbe Hinweis wurde nicht gefunden.")
                          : tr("These scopes are not comparable.", "Diese Bereiche sind nicht vergleichbar.")}</h4>
                      {remeasurement.reason && <p>{remeasurement.reason}</p>}
                      {remeasurement.followup && (
                        <div className="process-story-remeasure-grid">
                          <section>
                            <span>{tr("Baseline", "Ausgangswert")}</span>
                            <strong>{formatMeasure(remeasurement.baseline.value, remeasurement.baseline.unit)}</strong>
                            <small>{remeasurement.baseline.population_count.toLocaleString(localeTag())} {tr("items", "Vorgänge")} · {formatStoryDate(remeasurement.baseline.start_at)} – {formatStoryDate(remeasurement.baseline.end_at)}</small>
                          </section>
                          <section>
                            <span>{tr("Follow-up", "Folgemessung")}</span>
                            <strong>{formatMeasure(remeasurement.followup.value, remeasurement.followup.unit)}</strong>
                            <small>{remeasurement.followup.population_count.toLocaleString(localeTag())} {tr("items", "Vorgänge")} · {formatStoryDate(remeasurement.followup.start_at)} – {formatStoryDate(remeasurement.followup.end_at)}</small>
                          </section>
                        </div>
                      )}
                      {remeasurement.status === "comparable" && remeasurement.absolute_change != null && (
                        <p className="process-story-remeasure-delta">
                          <strong>{tr("Change", "Änderung")}:</strong> {remeasurement.baseline.unit === "seconds"
                            ? `${remeasurement.absolute_change > 0 ? "+" : "−"}${formatSeconds(Math.abs(remeasurement.absolute_change))}`
                            : `${remeasurement.absolute_change > 0 ? "+" : ""}${(remeasurement.absolute_change * 100).toLocaleString(localeTag(), { maximumFractionDigits: 1 })} ${tr("percentage points", "Prozentpunkte")}`}
                          {remeasurement.percentage_change != null && ` (${remeasurement.percentage_change > 0 ? "+" : ""}${remeasurement.percentage_change.toLocaleString(localeTag(), { maximumFractionDigits: 1 })}%)`}
                          {remeasurement.assessment === "improved" && ` · ${tr("Moved in the confirmed desired direction", "In die bestätigte gewünschte Richtung bewegt")}`}
                        </p>
                      )}
                      <details>
                        <summary>{tr("Evidence and limitations", "Nachweise und Einschränkungen")}</summary>
                        <p><strong>{tr("Baseline evidence", "Nachweise zum Ausgangswert")}:</strong> {remeasurement.baseline.evidence_refs.map((item) => item.label).join("; ") || tr("No representative row is available.", "Keine repräsentative Zeile verfügbar.")}</p>
                        {remeasurement.followup && <p><strong>{tr("Follow-up evidence", "Nachweise zur Folgemessung")}:</strong> {remeasurement.followup.evidence_refs.map((item) => item.label).join("; ") || tr("No representative row is available.", "Keine repräsentative Zeile verfügbar.")}</p>}
                        <ul>{remeasurement.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
                      </details>
                    </article>
                  )}
                </details>
              )}
            </details>
          )}

          <h3 id="finding-evidence-title">{tr("Affected items", "Betroffene Vorgänge")} ({selectedFinding.affectedCaseCount.toLocaleString(localeTag())})</h3>
          <div className="process-story-list" id="finding-evidence" aria-labelledby="finding-evidence-title">
            {visibleAffectedCaseIds.map((caseId) => (
              <div className="process-story-list-entry" key={caseId}>
                <button
                  aria-expanded={selectedCaseId === caseId}
                  aria-pressed={selectedCaseId === caseId}
                  className="process-story-list-item"
                  onClick={() => selectCase(caseId)}
                  type="button"
                >
                  <strong>{caseId}</strong>
                  <span>{selectedCaseId === caseId ? tr("Timeline shown below", "Zeitverlauf wird unten angezeigt") : tr("View timeline and source records", "Zeitverlauf und Quelldatensätze anzeigen")}</span>
                </button>
                {selectedCaseId === caseId && (
                  <section className="process-story-case" aria-live="polite" aria-labelledby="selected-case-title">
                    <h3 id="selected-case-title">{selectedCaseId}</h3>
                    {caseError && <StoryError message={caseError} />}
                    {!caseError && !caseDetail && <p>{tr("Loading the case timeline…", "Fallverlauf wird geladen…")}</p>}
                    {caseDetail && (
                      <>
                        <p>{caseDetail.event_count.toLocaleString(localeTag())} {tr("events in this case.", "Ereignisse in diesem Fall.")}</p>
                        <ol className="process-story-event-list">
                          {caseDetail.events.map((event, index) => <li key={`${event.activity}-${event.timestamp ?? ""}-${index}`}>{event.activity}{event.timestamp ? ` · ${event.timestamp}` : ""}</li>)}
                        </ol>
                      </>
                    )}
                    <h3>{tr("Source records", "Quelldatensätze")}</h3>
                    {visibleEvidence.length > 0 ? (
                      <div className="process-story-list">
                        {visibleEvidence.map((reference) => {
                          const available = reference.source_type === "event_log" && reference.source_log_id && reference.source_row_number;
                          return (
                            <button className="process-story-list-item" disabled={!available} key={sourceReferenceKey(reference)} onClick={() => selectSource(reference)} type="button">
                              <strong>{reference.label}</strong>
                              <span>{available ? `${reference.source_filename ?? tr("Source file", "Quelldatei")}, ${tr("row", "Zeile")} ${reference.source_row_number}` : tr("Source-row reference unavailable", "Quellzeilenverweis nicht verfügbar")}</span>
                            </button>
                          );
                        })}
                      </div>
                    ) : <p>{tr("No source-row reference is available for this case.", "Für diesen Fall ist kein Quellzeilenverweis verfügbar.")}</p>}
                    {sourceReference && (
                      <section className="process-story-source" aria-live="polite" aria-labelledby="source-row-title">
                        <div className="process-story-panel-header">
                          <h3 id="source-row-title">{tr("Source row", "Quellzeile")}</h3>
                          <button className="ghost" onClick={() => closeSelection("source")} type="button">{tr("Back", "Zurück")}</button>
                        </div>
                        {sourceError && <StoryError message={sourceError} />}
                        {!sourceError && !sourceRow && <p>{tr("Loading source row…", "Quellzeile wird geladen…")}</p>}
                        {sourceRow && (
                          <>
                            <p>{sourceRow.filename}, row {sourceRow.source_row_number}</p>
                            <dl className="process-story-source-values">
                              {Object.entries(sourceRow.values).map(([column, value]) => <div key={column}><dt>{column}</dt><dd>{String(value ?? "")}</dd></div>)}
                            </dl>
                          </>
                        )}
                      </section>
                    )}
                  </section>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {selectedFinding && askPanel}

      {missingFindingReviews.length > 0 && (
        <section className="process-story-review-warning" role="alert">
          <h2>{tr("Saved reviews needing attention", "Gespeicherte Prüfungen mit Klärungsbedarf")}</h2>
          {missingFindingReviews.map((review) => (
            <article key={review.finding_id}>
              <strong>{tr("A saved finding is no longer in the current results.", "Ein gespeicherter Hinweis ist nicht mehr in den aktuellen Ergebnissen enthalten.")}</strong>
              <p>{review.note || review.next_check}</p>
              <small>{tr("Saved with algorithm", "Gespeichert mit Algorithmus")}: {review.finding_algorithm_version}</small>
            </article>
          ))}
        </section>
      )}

      {story.limitations.length > 0 && (
        <details className="process-story-limitations">
          <summary>{state === "degraded" ? tr("Some results need extra care", "Einige Ergebnisse erfordern besondere Aufmerksamkeit") : tr("About these results", "Über diese Ergebnisse")}</summary>
          <div>
            <p>{tr("Open these notes to see what the available data could not confirm.", "Diese Hinweise zeigen, was mit den verfügbaren Daten nicht bestätigt werden konnte.")}</p>
            <ul>{story.limitations.map((limitation) => <li key={limitation.code}>{limitation.message}</li>)}</ul>
          </div>
        </details>
      )}

      {!selectedFinding && askPanel}
    </section>
  );
}
