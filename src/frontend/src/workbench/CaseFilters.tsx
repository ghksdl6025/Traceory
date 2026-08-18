import { Search } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

import { formatSeconds } from "../adapters/profileAdapter";
import { getCaseFilterOptions } from "../api/cases";
import { localeTag, tr } from "../locale";
import type { CaseFilterContext, CaseFilterMetadataResponse } from "../types/api";
import { ErrorMessage, formatShortDateTime } from "./WorkbenchUi";

type CaseFilterDraft = {
  startTime: string;
  endTime: string;
  variants: string[];
  activity: string;
  minHours: string;
  maxHours: string;
  attributeColumn: string;
  attributeValue: string;
};

function caseFilterDraft(context: CaseFilterContext): CaseFilterDraft {
  return {
    startTime: context.start_time ?? "",
    endTime: context.end_time ?? "",
    variants: context.variants?.length ? context.variants : context.variant ? [context.variant] : [],
    activity: context.activity ?? "",
    minHours: context.min_duration_seconds ? String(context.min_duration_seconds / 3600) : "",
    maxHours: context.max_duration_seconds ? String(context.max_duration_seconds / 3600) : "",
    attributeColumn: context.attribute_column ?? "",
    attributeValue: context.attribute_value ?? "",
  };
}

export function CaseFilterForm({
  context,
  logId,
  mode = "details",
  onApply,
  onDone,
}: {
  context: CaseFilterContext;
  logId: string | null;
  mode?: "details" | "drawer";
  onApply: (context: CaseFilterContext) => Promise<void>;
  onDone?: () => void;
}) {
  const [metadata, setMetadata] = useState<CaseFilterMetadataResponse | null>(null);
  const [metadataError, setMetadataError] = useState("");
  const [applyError, setApplyError] = useState("");
  const [draft, setDraft] = useState<CaseFilterDraft>(() => caseFilterDraft(context));
  const [variantQuery, setVariantQuery] = useState("");
  const [applying, setApplying] = useState(false);
  const formId = useId();
  const formRef = useRef<HTMLFormElement | null>(null);

  useEffect(() => {
    setDraft(caseFilterDraft(context));
  }, [context]);

  useEffect(() => {
    if (!logId) return;
    setMetadataError("");
    getCaseFilterOptions(logId, draft.attributeColumn || undefined)
      .then(setMetadata)
      .catch((error) => setMetadataError(error instanceof Error ? error.message : "Could not load filter choices."));
  }, [logId, draft.attributeColumn]);

  const timeMin = toDateTimeInput(metadata?.time_start);
  const timeMax = toDateTimeInput(metadata?.time_end);
  const durationMinHours = secondsToHours(metadata?.duration_min_seconds);
  const durationMaxHours = secondsToHours(metadata?.duration_max_seconds);
  const invalidTimeRange = Boolean(draft.startTime && draft.endTime && draft.startTime > draft.endTime);
  const invalidTimeBounds = Boolean(
    (draft.startTime && ((timeMin && draft.startTime < timeMin) || (timeMax && draft.startTime > timeMax)))
    || (draft.endTime && ((timeMin && draft.endTime < timeMin) || (timeMax && draft.endTime > timeMax))),
  );
  const invalidDurationRange = Boolean(
    draft.minHours && draft.maxHours && Number(draft.minHours) > Number(draft.maxHours),
  );
  const invalidDurationBounds = Boolean(
    (draft.minHours && ((durationMinHours && Number(draft.minHours) < Number(durationMinHours)) || (durationMaxHours && Number(draft.minHours) > Number(durationMaxHours))))
    || (draft.maxHours && ((durationMinHours && Number(draft.maxHours) < Number(durationMinHours)) || (durationMaxHours && Number(draft.maxHours) > Number(durationMaxHours)))),
  );
  const invalidAttribute = Boolean(draft.attributeColumn && !draft.attributeValue);
  const timeError = invalidTimeRange
    ? tr("From must be earlier than To.", "Von muss vor Bis liegen.")
    : invalidTimeBounds
      ? tr("Choose a time inside this file's date range.", "Wählen Sie eine Zeit innerhalb des Dateibereichs dieser Datei.")
      : "";
  const durationError = invalidDurationRange
    ? tr("Minimum duration cannot exceed maximum duration.", "Die Mindestdauer darf die Höchstdauer nicht überschreiten.")
    : invalidDurationBounds
      ? tr("Choose a duration inside this file's range.", "Wählen Sie eine Dauer innerhalb des Bereichs dieser Datei.")
      : "";
  const attributeError = invalidAttribute ? tr("Choose an attribute value.", "Wählen Sie einen Attributwert.") : "";
  const invalid = Boolean(timeError || durationError || attributeError);
  const dirty = JSON.stringify(draft) !== JSON.stringify(caseFilterDraft(context));
  const normalizedVariantQuery = variantQuery.trim().toLocaleLowerCase();
  const matchingVariants = (metadata?.variants ?? []).filter((item) => (
    !normalizedVariantQuery || item.value.toLocaleLowerCase().includes(normalizedVariantQuery)
  ));
  const visibleVariants = matchingVariants.slice(0, 50);
  const selectedVariantItems = (metadata?.variants ?? [])
    .filter((item) => draft.variants.includes(item.value))
    .reduce((total, item) => total + item.case_count, 0);

  function toggleVariant(value: string) {
    setDraft((current) => ({
      ...current,
      variants: current.variants.includes(value)
        ? current.variants.filter((variant) => variant !== value)
        : [...current.variants, value],
    }));
  }

  async function apply() {
    if (invalid) {
      formRef.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
      return;
    }
    if (applying) return;
    setApplyError("");
    setApplying(true);
    try {
      await onApply({
        start_time: draft.startTime || null,
        end_time: draft.endTime || null,
        variants: draft.variants,
        activity: draft.activity || null,
        min_duration_seconds: draft.minHours ? Number(draft.minHours) * 3600 : null,
        max_duration_seconds: draft.maxHours ? Number(draft.maxHours) * 3600 : null,
        attribute_column: draft.attributeColumn || null,
        attribute_value: draft.attributeValue || null,
      });
      onDone?.();
    } catch (error) {
      setApplyError(error instanceof Error ? error.message : tr("Could not apply filters.", "Filter konnten nicht angewendet werden."));
    } finally {
      setApplying(false);
    }
  }

  async function clear() {
    if (applying) return;
    setDraft(caseFilterDraft({ preset: "all" }));
    setApplyError("");
    setApplying(true);
    try {
      await onApply({ preset: "all" });
      onDone?.();
    } catch (error) {
      setApplyError(error instanceof Error ? error.message : tr("Could not clear filters.", "Filter konnten nicht zurückgesetzt werden."));
    } finally {
      setApplying(false);
    }
  }

  const form = (
    <form className="case-filter-form" noValidate onSubmit={(event) => { event.preventDefault(); void apply(); }} ref={formRef}>
      <p className="filter-help">{tr("Choices and limits come from this work file.", "Auswahl und Grenzen stammen aus dieser Arbeitsdatei.")}</p>
      {dirty && <p className="filter-draft-status" role="status">{tr("Changes not applied", "Änderungen noch nicht angewendet")}</p>}
      {metadataError && <ErrorMessage message={metadataError} title={tr("Filter choices could not be loaded", "Filterauswahl konnte nicht geladen werden")} />}
      {applyError && <ErrorMessage message={applyError} title={tr("Filters were not changed", "Filter wurden nicht geändert")} />}
      <div className="case-filter-fields">
        <label>{tr("From", "Von")}<input aria-describedby={timeError ? `${formId}-time-error` : undefined} aria-invalid={Boolean(timeError)} autoComplete="off" max={timeMax} min={timeMin} name="filter-start-time" type="datetime-local" value={draft.startTime} onChange={(event) => setDraft({ ...draft, startTime: event.target.value })} /></label>
        <label>{tr("To", "Bis")}<input aria-describedby={timeError ? `${formId}-time-error` : undefined} aria-invalid={Boolean(timeError)} autoComplete="off" max={timeMax} min={timeMin} name="filter-end-time" type="datetime-local" value={draft.endTime} onChange={(event) => setDraft({ ...draft, endTime: event.target.value })} />{timeError && <small className="filter-field-error" id={`${formId}-time-error`} role="alert">{timeError}</small>}</label>
        <label>{tr("Step", "Schritt")}<select autoComplete="off" name="filter-activity" value={draft.activity} onChange={(event) => setDraft({ ...draft, activity: event.target.value })}><option value="">{tr("Any step", "Beliebiger Schritt")}</option>{metadata?.activities.map((item) => <option key={item.value} value={item.value}>{item.value} ({item.case_count})</option>)}</select></label>
        <fieldset className="case-filter-variants">
          <legend>{tr("Variants", "Varianten")}</legend>
          <div className="case-filter-variant-search">
            <Search aria-hidden="true" />
            <input
              aria-label={tr("Search routes", "Routen suchen")}
              autoComplete="off"
              name="filter-variant-search"
              onChange={(event) => setVariantQuery(event.target.value)}
              placeholder={tr("Search step names in a route", "Schrittnamen in einer Route suchen")}
              type="search"
              value={variantQuery}
            />
          </div>
          <div className="case-filter-variant-summary" aria-live="polite">
            <span>{tr(`${draft.variants.length} selected`, `${draft.variants.length} ausgew\u00e4hlt`)}</span>
            {draft.variants.length > 0 && <span>{selectedVariantItems.toLocaleString(localeTag())} {tr("items before other conditions", "Vorg\u00e4nge vor weiteren Bedingungen")}</span>}
          </div>
          <div className="case-filter-variant-list">
            {visibleVariants.map((item) => (
              <label key={item.value} title={item.value.replaceAll(" -> ", " \u2192 ")}>
                <input checked={draft.variants.includes(item.value)} onChange={() => toggleVariant(item.value)} type="checkbox" />
                <span>{shortVariant(item.value).replaceAll(" -> ", " \u2192 ")}</span>
                <small>{item.case_count.toLocaleString(localeTag())}</small>
              </label>
            ))}
            {!visibleVariants.length && <p>{tr("No matching routes", "Keine passenden Routen")}</p>}
          </div>
          <small className="case-filter-variant-count">
            {matchingVariants.length > visibleVariants.length
              ? tr(`Showing first ${visibleVariants.length} of ${matchingVariants.length} matches. Refine the search to narrow the list.`, `Die ersten ${visibleVariants.length} von ${matchingVariants.length} Treffern werden angezeigt. Suche weiter eingrenzen.`)
              : tr(`${matchingVariants.length} of ${metadata?.variants.length ?? 0} routes`, `${matchingVariants.length} von ${metadata?.variants.length ?? 0} Routen`)}
          </small>
        </fieldset>
        <label>{tr("Minimum duration (hours)", "Mindestdauer (Stunden)")}<input aria-describedby={durationError ? `${formId}-duration-error` : undefined} aria-invalid={Boolean(durationError)} autoComplete="off" max={durationMaxHours} min={durationMinHours} name="filter-min-duration" step="0.1" type="number" value={draft.minHours} onChange={(event) => setDraft({ ...draft, minHours: event.target.value })} /></label>
        <label>{tr("Maximum duration (hours)", "Höchstdauer (Stunden)")}<input aria-describedby={durationError ? `${formId}-duration-error` : undefined} aria-invalid={Boolean(durationError)} autoComplete="off" max={durationMaxHours} min={durationMinHours} name="filter-max-duration" step="0.1" type="number" value={draft.maxHours} onChange={(event) => setDraft({ ...draft, maxHours: event.target.value })} />{durationError && <small className="filter-field-error" id={`${formId}-duration-error`} role="alert">{durationError}</small>}</label>
        <label>{tr("Attribute", "Attribut")}<select autoComplete="off" name="filter-attribute" value={draft.attributeColumn} onChange={(event) => setDraft({ ...draft, attributeColumn: event.target.value, attributeValue: "" })}><option value="">{tr("No attribute", "Kein Attribut")}</option>{metadata?.attribute_columns.map((column) => <option key={column}>{column}</option>)}</select></label>
        <label>{tr("Attribute value", "Attributwert")}<select aria-describedby={attributeError ? `${formId}-attribute-error` : undefined} aria-invalid={Boolean(attributeError)} autoComplete="off" disabled={!draft.attributeColumn} name="filter-attribute-value" value={draft.attributeValue} onChange={(event) => setDraft({ ...draft, attributeValue: event.target.value })}><option value="">{tr("Choose a value", "Wert auswählen")}</option>{metadata?.attribute_values.map((item) => <option key={item.value} value={item.value}>{item.value} ({item.case_count})</option>)}</select>{attributeError && <small className="filter-field-error" id={`${formId}-attribute-error`} role="alert">{attributeError}</small>}</label>
      </div>
      <div className="filter-presets">
        <button className="filter-preset-button" onClick={() => setDraft({ ...draft, startTime: timeMin, endTime: timeMax })} type="button">{tr("Use full date range", "Gesamten Zeitraum verwenden")}</button>
        {metadata?.duration_p50_seconds != null && <button className="filter-preset-button" onClick={() => setDraft({ ...draft, minHours: secondsToHours(metadata.duration_p50_seconds) })} type="button">{tr("At least median", "Mindestens Median")}</button>}
        {metadata?.duration_p80_seconds != null && <button className="filter-preset-button" onClick={() => setDraft({ ...draft, minHours: secondsToHours(metadata.duration_p80_seconds) })} type="button">{tr("Slowest 20%", "Langsamste 20 %")}</button>}
        {metadata?.duration_p95_seconds != null && <button className="filter-preset-button" onClick={() => setDraft({ ...draft, minHours: secondsToHours(metadata.duration_p95_seconds) })} type="button">{tr("Slowest 5%", "Langsamste 5 %")}</button>}
      </div>
      <div className="filter-actions">
        <button className="ghost" disabled={applying} onClick={() => void clear()} type="button">{tr("Clear filters", "Filter zurücksetzen")}</button>
        <button className="primary-button" disabled={applying} type="submit">{applying ? tr("Applying…", "Wird angewendet…") : tr("Apply filters", "Filter anwenden")}</button>
      </div>
    </form>
  );

  return mode === "drawer" ? (
    <div className="advanced-case-filters route-reel-filter-form">{form}</div>
  ) : (
    <details className="advanced-case-filters">
      <summary>{tr("More filters", "Weitere Filter")}</summary>
      {form}
    </details>
  );
}

export function ActiveFilterSummary({ context }: { context: CaseFilterContext }) {
  const variants = context.variants?.length ? context.variants : context.variant ? [context.variant] : [];
  const labels = [
    context.start_time && `From ${formatShortDateTime(context.start_time)}`,
    context.end_time && `To ${formatShortDateTime(context.end_time)}`,
    context.activity && `Step: ${context.activity}`,
    variants.length === 1 && `Route: ${shortVariant(variants[0])}`,
    variants.length > 1 && `${variants.length} routes`,
    context.min_duration_seconds != null && `Min ${formatSeconds(context.min_duration_seconds)}`,
    context.max_duration_seconds != null && `Max ${formatSeconds(context.max_duration_seconds)}`,
    context.attribute_column && context.attribute_value && `${context.attribute_column}: ${context.attribute_value}`,
  ].filter(Boolean) as string[];
  return labels.length ? <div className="active-filter-chips">{labels.map((label) => <span key={label}>{label}</span>)}</div> : null;
}


function toDateTimeInput(value?: string | null): string {
  return value ? value.slice(0, 16) : "";
}

function secondsToHours(value?: number | null): string {
  return value == null ? "" : String(Math.round(value / 360) / 10);
}

export function shortVariant(value: string): string {
  return value.length > 62 ? `${value.slice(0, 59)}…` : value;
}
