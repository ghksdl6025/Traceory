import { useEffect, useState } from "react";
import {
  clearFindingReview,
  createJourney,
  getJourney,
  getJourneyByGeneratedLog,
  remeasureFinding,
  saveFindingReview,
} from "../../api/journeys";
import { listLogs } from "../../api/logs";
import { tr } from "../../locale";
import type {
  FindingRemeasureResponse,
  FindingReviewRecord,
  FindingReviewRequest,
  LogUploadResponse,
} from "../../types/api";
import type { ProcessStoryViewModel } from "./adapter";

const emptyReviewDraft: FindingReviewRequest = {
  status: "new",
  note: "",
  next_check: "",
  review_after: "",
  expected_direction: "unknown",
  user_confirmed_target: null,
  verdict: null,
  correction: null,
};

export function useFindingReviews(
  story: ProcessStoryViewModel | undefined,
  selectedFindingId: string | null,
  onStoryRefresh?: () => void,
) {
  const [reviews, setReviews] = useState<Record<string, FindingReviewRecord>>({});
  const [journeyId, setJourneyId] = useState<string | null>(null);
  const [draft, setDraft] = useState<FindingReviewRequest>(emptyReviewDraft);
  const [state, setState] = useState<"idle" | "loading" | "saving" | "error">("idle");
  const [error, setError] = useState("");
  const [inferenceCorrection, setInferenceCorrection] = useState("");
  const [inferenceFeedbackState, setInferenceFeedbackState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [inferenceFeedbackError, setInferenceFeedbackError] = useState("");
  const [followupLogs, setFollowupLogs] = useState<LogUploadResponse[]>([]);
  const [followupLogId, setFollowupLogId] = useState("");
  const [remeasurement, setRemeasurement] = useState<FindingRemeasureResponse | null>(null);
  const [remeasureState, setRemeasureState] = useState<"idle" | "loading" | "error">("idle");
  const [remeasureError, setRemeasureError] = useState("");
  const selectedFinding = story?.findings.find((finding) => finding.findingId === selectedFindingId) ?? null;
  const priorityFinding = story?.findings.find((finding) => finding.findingId === story.priorityFindingId) ?? story?.findings[0];

  useEffect(() => {
    if (!story) {
      setReviews({});
      setJourneyId(null);
      return;
    }
    let current = true;
    setState("loading");
    setError("");
    const loadJourney = story.journeyId.startsWith("log:")
      ? getJourneyByGeneratedLog(story.generatedLogId)
      : getJourney(story.journeyId);
    loadJourney
      .then((journey) => {
        if (!current) return;
        setJourneyId(journey.journey_id);
        setReviews(journey.finding_reviews ?? {});
        setState("idle");
      })
      .catch((loadError: unknown) => {
        if (!current) return;
        if (story.journeyId.startsWith("log:")) {
          setJourneyId(null);
          setReviews({});
          setState("idle");
        } else {
          setState("error");
          setError(loadError instanceof Error ? loadError.message : "Saved reviews could not be loaded.");
        }
      });
    return () => { current = false; };
  }, [story?.journeyId]);

  useEffect(() => {
    const review = selectedFindingId ? reviews[selectedFindingId] : undefined;
    setDraft(review ? {
      status: review.status,
      note: review.note,
      next_check: review.next_check,
      review_after: review.review_after,
      expected_direction: review.expected_direction,
      user_confirmed_target: review.user_confirmed_target ?? null,
      verdict: review.verdict ?? null,
      correction: review.correction ?? null,
    } : emptyReviewDraft);
    setError("");
  }, [reviews, selectedFindingId]);

  useEffect(() => {
    setRemeasurement(null);
    setRemeasureError("");
    setFollowupLogId("");
    if (!story || !selectedFindingId || !reviews[selectedFindingId]) return;
    let current = true;
    listLogs(100).then((logs) => {
      if (!current) return;
      setFollowupLogs(logs.filter((log) => log.log_id !== story.generatedLogId && log.transformation_type === "journey_event_log"));
    }).catch((loadError: unknown) => {
      if (current) setRemeasureError(loadError instanceof Error ? loadError.message : "Later data could not be listed.");
    });
    return () => { current = false; };
  }, [story?.generatedLogId, selectedFindingId, reviews]);

  function updateTarget(field: "value" | "unit" | "evidence_reference", value: string) {
    setDraft((current) => ({
      ...current,
      user_confirmed_target: {
        value: current.user_confirmed_target?.value ?? "",
        unit: current.user_confirmed_target?.unit ?? "",
        evidence_reference: current.user_confirmed_target?.evidence_reference ?? "",
        [field]: value,
      },
    }));
  }

  async function saveInferenceFeedback(
    verdict: NonNullable<FindingReviewRequest["verdict"]>,
    correction = "",
  ) {
    if (!story || !story.inference || !priorityFinding) return;
    if (verdict === "corrected" && !correction.trim()) return;
    setInferenceFeedbackState("saving");
    setInferenceFeedbackError("");
    try {
      const previous = reviews[priorityFinding.findingId];
      const targetJourneyId = journeyId ?? (await createJourney([story.generatedLogId])).journey_id;
      setJourneyId(targetJourneyId);
      const journey = await saveFindingReview(targetJourneyId, priorityFinding.findingId, {
        status: previous?.status ?? "reviewing",
        note: previous?.note ?? "",
        next_check: previous?.next_check ?? story.inference.nextCheck,
        review_after: previous?.review_after ?? new Date().toISOString().slice(0, 10),
        expected_direction: previous?.expected_direction ?? "unknown",
        user_confirmed_target: previous?.user_confirmed_target ?? null,
        verdict,
        correction: verdict === "corrected" ? correction.trim() : null,
        priority_source_hint: story.priority.source,
      });
      setReviews(journey.finding_reviews ?? {});
      setInferenceFeedbackState("saved");
      if (verdict === "corrected") setInferenceCorrection("");
      if (verdict === "corrected" || verdict === "rejected") onStoryRefresh?.();
    } catch (saveError) {
      setInferenceFeedbackState("error");
      setInferenceFeedbackError(saveError instanceof Error ? saveError.message : "This feedback could not be saved.");
    }
  }

  async function persist() {
    if (!story || !selectedFinding || story.journeyId.startsWith("log:") || !draft.next_check.trim() || !draft.review_after) return;
    const target = draft.user_confirmed_target;
    if (target && (Boolean(target.value.trim()) !== Boolean(target.unit.trim()))) {
      setError(tr("Enter both a target value and unit, or leave both empty.", "Geben Sie Zielwert und Einheit ein oder lassen Sie beide Felder leer."));
      return;
    }
    setState("saving");
    setError("");
    try {
      const journey = await saveFindingReview(story.journeyId, selectedFinding.findingId, {
        ...draft,
        priority_source_hint: story.priority.source,
        note: draft.note.trim(),
        next_check: draft.next_check.trim(),
        user_confirmed_target: target?.value.trim() && target.unit.trim() ? {
          value: target.value.trim(),
          unit: target.unit.trim(),
          evidence_reference: target.evidence_reference?.trim() || null,
        } : null,
      });
      setReviews(journey.finding_reviews ?? {});
      setState("idle");
    } catch (saveError) {
      setState("error");
      setError(saveError instanceof Error ? saveError.message : "This review could not be saved.");
    }
  }

  async function remove() {
    if (!story || !selectedFinding || story.journeyId.startsWith("log:")) return;
    setState("saving");
    setError("");
    try {
      const journey = await clearFindingReview(story.journeyId, selectedFinding.findingId);
      setReviews(journey.finding_reviews ?? {});
      setState("idle");
    } catch (removeError) {
      setState("error");
      setError(removeError instanceof Error ? removeError.message : "This review could not be cleared.");
    }
  }

  async function compareWithLaterData() {
    if (!story || !selectedFinding || !followupLogId || story.journeyId.startsWith("log:")) return;
    setRemeasureState("loading");
    setRemeasureError("");
    try {
      setRemeasurement(await remeasureFinding(story.journeyId, selectedFinding.findingId, followupLogId));
      setRemeasureState("idle");
    } catch (compareError) {
      setRemeasureState("error");
      setRemeasureError(compareError instanceof Error ? compareError.message : "The later data could not be compared.");
    }
  }

  return {
    reviews,
    draft,
    setDraft,
    state,
    error,
    inferenceCorrection,
    setInferenceCorrection,
    inferenceFeedbackState,
    inferenceFeedbackError,
    followupLogs,
    followupLogId,
    setFollowupLogId,
    clearRemeasurement: () => setRemeasurement(null),
    remeasurement,
    remeasureState,
    remeasureError,
    updateTarget,
    saveInferenceFeedback,
    persist,
    remove,
    compareWithLaterData,
  };
}
