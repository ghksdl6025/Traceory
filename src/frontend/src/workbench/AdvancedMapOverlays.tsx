import { Search, X } from "lucide-react";
import type { KeyboardEventHandler, RefObject } from "react";
import { localeTag, tr } from "../locale";
import type {
  CaseFilterContext,
  CaseFilterOption,
  ProcessMapNode,
} from "../types/api";
import { ActiveFilterSummary, CaseFilterForm } from "./CaseFilters";
import { CaseFilterGroups } from "./WorkbenchUi";

export function AdvancedMapActivitySearch({
  open,
  results,
  activeIndex,
  query,
  inputRef,
  onQueryChange,
  onKeyDown,
  onClose,
  onChoose,
}: {
  open: boolean;
  results: ProcessMapNode[];
  activeIndex: number;
  query: string;
  inputRef: RefObject<HTMLInputElement | null>;
  onQueryChange: (query: string) => void;
  onKeyDown: KeyboardEventHandler<HTMLInputElement>;
  onClose: () => void;
  onChoose: (activity: string) => void;
}) {
  if (!open) return null;
  return (
    <section aria-label={tr("Find a step", "Schritt suchen")} className="route-reel-activity-search" id="route-reel-activity-search" role="search">
      <div className="route-reel-activity-search-field">
        <Search aria-hidden="true" />
        <input
          aria-activedescendant={results[activeIndex] ? `activity-search-result-${activeIndex}` : undefined}
          aria-autocomplete="list"
          aria-controls="route-reel-activity-results"
          aria-expanded="true"
          aria-label={tr("Step name", "Schrittname")}
          onChange={(event) => onQueryChange(event.target.value)}
          onKeyDown={onKeyDown}
          placeholder={tr("Type a step name", "Schrittnamen eingeben")}
          ref={inputRef}
          role="combobox"
          type="search"
          value={query}
        />
        <button aria-label={tr("Close step search", "Schrittsuche schließen")} onClick={onClose} type="button"><X aria-hidden="true" /></button>
      </div>
      <div className="route-reel-activity-results" id="route-reel-activity-results" role="listbox">
        {results.length ? results.map((node, index) => (
          <button
            aria-selected={index === activeIndex}
            id={`activity-search-result-${index}`}
            key={node.id}
            onClick={() => onChoose(node.label)}
            role="option"
            type="button"
          >
            <span>{node.label}</span>
            <small>{node.case_count.toLocaleString(localeTag())} {tr("items", "Vorgänge")}</small>
          </button>
        )) : <p>{tr("No matching step", "Kein passender Schritt")}</p>}
      </div>
    </section>
  );
}

export function AdvancedMapFilterDrawer({
  open,
  closeButtonRef,
  onClose,
  scopeCount,
  totalItems,
  context,
  status,
  filters,
  selectedFilterKey,
  logId,
  onApply,
}: {
  open: boolean;
  closeButtonRef: RefObject<HTMLButtonElement | null>;
  onClose: () => void;
  scopeCount: number;
  totalItems: number;
  context: CaseFilterContext;
  status: "idle" | "loading" | "loaded" | "error";
  filters: CaseFilterOption[];
  selectedFilterKey: string;
  logId: string | null;
  onApply: (context: CaseFilterContext) => Promise<void>;
}) {
  if (!open) return null;
  return (
    <aside className="route-reel-filter-drawer" id="route-reel-filters" aria-labelledby="route-reel-filter-title">
      <header className="route-reel-filter-head">
        <div>
          <h2 id="route-reel-filter-title">{tr("Filters", "Filter")}</h2>
          <p>{tr(
            "Change which items are included across the map, routes, statistics, and items.",
            "Legen Sie fest, welche Vorgänge in Karte, Routen und Kennzahlen enthalten sind.",
          )}</p>
        </div>
        <button
          aria-label={tr("Close filters", "Filter schließen")}
          className="route-reel-filter-close"
          onClick={onClose}
          ref={closeButtonRef}
          type="button"
        >
          <X aria-hidden="true" />
        </button>
      </header>
      <div className="route-reel-filter-body">
        <section className="route-reel-current-scope" aria-live="polite">
          <span>{tr("Current scope", "Aktueller Umfang")}</span>
          <strong>{scopeCount.toLocaleString(localeTag())} / {totalItems.toLocaleString(localeTag())} {tr("items", "Vorgänge")}</strong>
          <ActiveFilterSummary context={context} />
        </section>
        <section aria-busy={status === "loading"} className="route-reel-quick-filters" aria-labelledby="route-reel-quick-filter-title">
          <h3 id="route-reel-quick-filter-title">{tr("Quick filters", "Schnellfilter")}</h3>
          <CaseFilterGroups
            filters={filters}
            selected={selectedFilterKey}
            onSelect={async (filterKey) => {
              if (status === "loading") return;
              await onApply({ preset: filterKey });
              onClose();
            }}
          />
        </section>
        <section className="route-reel-custom-filters" aria-labelledby="route-reel-custom-filter-title">
          <h3 id="route-reel-custom-filter-title">{tr("Choose conditions", "Bedingungen auswählen")}</h3>
          <CaseFilterForm
            context={context}
            logId={logId}
            mode="drawer"
            onApply={onApply}
            onDone={onClose}
          />
        </section>
      </div>
    </aside>
  );
}
