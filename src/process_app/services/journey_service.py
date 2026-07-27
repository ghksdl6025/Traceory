from datetime import UTC, datetime
import hashlib
from itertools import combinations
from pathlib import Path
from uuid import uuid4

import pandas as pd

from process_app.config import settings
from process_app.schemas.api_journeys import (
    JourneyCreateRequest,
    JourneyFileSummary,
    ProcessDraftResponse,
    JourneyRecipe,
    JourneyRecipeCompatibility,
    JourneyRecipeRelationship,
    JourneyRecipeSource,
    JourneyRecipeStep,
    JourneyRecord,
    RelationshipSuggestion,
    RelationshipSuggestionsResponse,
    JourneyStep,
    JourneyStepEvent,
    JourneyStepPreviewResponse,
)
from process_app.schemas.api_log_profile import LogValidationIssue
from process_app.schemas.api_logs import LogProcessContext
from process_app.services.log_service import LogService
from process_app.storage.file_store import JsonFileStore
from tools.event_log_io import read_event_log


_IDENTIFIER_HINTS = ("id", "number", "no", "code", "reference", "ref")
_NON_IDENTIFIER_HINTS = (
    "amount",
    "total",
    "price",
    "cost",
    "quantity",
    "qty",
    "percent",
    "percentage",
    "rate",
    "duration",
    "balance",
    "revenue",
    "tax",
    "vat",
    "discount",
    "fee",
    "date",
    "time",
)


class JourneyService:
    def __init__(
        self,
        store: JsonFileStore | None = None,
        log_service: LogService | None = None,
    ) -> None:
        self.store = store or JsonFileStore(settings.data_dir / "journeys_index.json")
        self.recipes = JsonFileStore(settings.data_dir / "journey_recipes_index.json")
        self.history = JsonFileStore(settings.data_dir / "journey_history_index.json")
        self.logs = log_service or LogService()

    def create(self, request: JourneyCreateRequest) -> JourneyRecord:
        if len(set(request.log_ids)) != len(request.log_ids):
            raise ValueError("Choose different files.")
        if any(self.logs.get_log(log_id) is None for log_id in request.log_ids):
            raise LookupError("One or more uploaded files were not found.")
        record = JourneyRecord(
            journey_id=uuid4().hex,
            log_ids=request.log_ids,
            goal=request.goal,
            case_label=request.case_label,
            created_at=datetime.now(UTC),
            status="review_relationships",
        )
        self.store.set(record.journey_id, record.model_dump(mode="json"))
        return record

    def get(self, journey_id: str) -> JourneyRecord | None:
        payload = self.store.get(journey_id)
        return JourneyRecord(**payload) if payload else None

    def recipe_options(self, journey_id: str) -> list[JourneyRecipeCompatibility]:
        journey = self.get(journey_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        sources = self._source_files(journey)
        return [
            JourneyRecipeCompatibility(
                recipe=recipe,
                compatible=not reasons,
                reasons=reasons,
            )
            for recipe in (
                JourneyRecipe(**payload) for payload in self.recipes.all().values()
            )
            for _, reasons in [_match_recipe_sources(recipe, sources)]
        ]

    def save_recipe(self, journey_id: str) -> JourneyRecipe:
        journey = self.get(journey_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        relationships = journey.confirmed_relationships or (
            [journey.confirmed_relationship] if journey.confirmed_relationship else []
        )
        if not relationships or not journey.confirmed_steps:
            raise ValueError("Confirm relationships and journey steps before saving a setup.")

        source_index = {log_id: index for index, log_id in enumerate(journey.log_ids)}
        required_columns: list[set[str]] = [set() for _ in journey.log_ids]
        recipe_relationships = []
        for relationship in relationships:
            left_index = source_index[relationship.left_log_id]
            right_index = source_index[relationship.right_log_id]
            required_columns[left_index].add(relationship.left_column)
            required_columns[right_index].add(relationship.right_column)
            recipe_relationships.append(
                JourneyRecipeRelationship(
                    left_source_index=left_index,
                    right_source_index=right_index,
                    left_column=relationship.left_column,
                    right_column=relationship.right_column,
                )
            )
        recipe_steps = []
        for step in journey.confirmed_steps:
            index = source_index[step.source_log_id]
            required_columns[index].add(step.timestamp_column)
            recipe_steps.append(
                JourneyRecipeStep(
                    source_index=index,
                    timestamp_column=step.timestamp_column,
                    activity_name=step.activity_name,
                    included=step.included,
                )
            )
        logs = [self.logs.get_log(log_id) for log_id in journey.log_ids]
        if any(log is None for log in logs):
            raise LookupError("A file used by this journey is no longer available.")
        names = [Path(log.original_filename).stem for log in logs if log is not None]
        recipe = JourneyRecipe(
            recipe_id=uuid4().hex,
            name=" + ".join(names[:3]) + (" + more" if len(names) > 3 else ""),
            created_at=datetime.now(UTC),
            sources=[
                JourneyRecipeSource(
                    source_index=index,
                    filename=log.original_filename,
                    required_columns=sorted(required_columns[index]),
                )
                for index, log in enumerate(logs)
                if log is not None
            ],
            relationships=recipe_relationships,
            steps=recipe_steps,
        )
        self.recipes.set(recipe.recipe_id, recipe.model_dump(mode="json"))
        return recipe

    def apply_recipe(self, journey_id: str, recipe_id: str) -> JourneyRecord:
        journey = self.get(journey_id)
        payload = self.recipes.get(recipe_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        if payload is None:
            raise LookupError("Saved setup was not found.")
        recipe = JourneyRecipe(**payload)
        sources = self._source_files(journey)
        source_map, reasons = _match_recipe_sources(recipe, sources)
        if reasons:
            raise ValueError("This setup does not match these files: " + " ".join(reasons))

        relationships: list[RelationshipSuggestion] = []
        for item in recipe.relationships:
            left_log, left = sources[source_map[item.left_source_index]]
            right_log, right = sources[source_map[item.right_source_index]]
            relationship = _find_relationship(
                left_log,
                left,
                right_log,
                right,
                item.left_column,
                item.right_column,
            )
            if relationship is None:
                raise ValueError("Saved identifier values no longer overlap reliably.")
            relationships.append(relationship)
        mapped_sources = _propagate_case_ids(
            journey.log_ids[0],
            sources,
            relationships,
        )
        steps = [
            JourneyStep(
                step_id=hashlib.sha256(
                    f"{sources[source_map[item.source_index]][0].log_id}:{item.timestamp_column}".encode()
                ).hexdigest()[:12],
                source_log_id=sources[source_map[item.source_index]][0].log_id,
                source_filename=sources[source_map[item.source_index]][0].original_filename,
                timestamp_column=item.timestamp_column,
                activity_name=item.activity_name,
                included=item.included,
            )
            for item in recipe.steps
        ]
        preview = _preview_steps(journey_id, steps, mapped_sources)
        if len(preview.events) < 2:
            raise ValueError("Saved steps no longer produce a usable journey.")
        updated = journey.model_copy(
            update={
                "status": "steps_confirmed",
                "confirmed_relationship": relationships[0],
                "confirmed_relationships": relationships,
                "confirmed_steps": steps,
                "example_journey": preview.events,
                "warnings_reviewed": False,
                "generated_log_id": None,
                "first_finding": None,
                "applied_recipe_id": recipe.recipe_id,
            }
        )
        return self._save_update(journey, updated)

    def undo(self, journey_id: str) -> JourneyRecord:
        journey = self.get(journey_id)
        previous = self.history.get(journey_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        if previous is None:
            raise ValueError("There is no journey change to undo.")
        restored = JourneyRecord(**previous).model_copy(update={"undo_available": False})
        self.store.set(journey_id, restored.model_dump(mode="json"))
        self.history.delete(journey_id)
        return restored

    def suggest_relationships(self, journey_id: str) -> RelationshipSuggestionsResponse:
        journey = self.get(journey_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        logs = [self.logs.get_log(log_id) for log_id in journey.log_ids]
        if any(log is None for log in logs):
            raise LookupError("A file used by this journey is no longer available.")
        sources = [
            (log, read_event_log(Path(log.stored_path)))
            for log in logs
            if log is not None
        ]
        suggestions = [
            suggestion
            for (left_log, left), (right_log, right) in combinations(sources, 2)
            for suggestion in _relationship_suggestions(
                left_log, left, right_log, right, limit=3
            )
        ]
        suggestions.sort(
            key=lambda item: (
                min(item.left_match_rate, item.right_match_rate),
                item.matched_distinct_count,
            ),
            reverse=True,
        )
        warnings = [] if suggestions else ["No reliable shared identifier was found."]
        return RelationshipSuggestionsResponse(
            journey_id=journey_id,
            files=[_file_summary(log, frame) for log, frame in sources],
            suggestions=suggestions,
            recommended_suggestion_ids=_recommended_relationships(
                journey.log_ids, suggestions
            ),
            warnings=warnings,
        )

    def confirm(self, journey_id: str, suggestion_ids: list[str]) -> JourneyRecord:
        journey = self.get(journey_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        available = {
            item.suggestion_id: item
            for item in self.suggest_relationships(journey_id).suggestions
        }
        selected = [available[item] for item in dict.fromkeys(suggestion_ids) if item in available]
        if len(selected) != len(set(suggestion_ids)) or not selected:
            raise ValueError("Relationship suggestion is no longer available.")
        if not _all_files_connected(journey.log_ids, selected):
            raise ValueError("Connect every file to the first file before continuing.")
        updated = journey.model_copy(
            update={
                "status": "relationship_confirmed",
                "confirmed_relationship": selected[0],
                "confirmed_relationships": selected,
            }
        )
        return self._save_update(journey, updated)

    def process_draft(self, journey_id: str) -> ProcessDraftResponse:
        journey = self.get(journey_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        relationship_response = self.suggest_relationships(journey_id)
        recommended = {
            item.suggestion_id: item
            for item in relationship_response.suggestions
        }
        relationships = [
            recommended[item]
            for item in relationship_response.recommended_suggestion_ids
            if item in recommended
        ]
        if len(relationships) != len(journey.log_ids) - 1:
            return ProcessDraftResponse(
                journey_id=journey_id,
                title="Your process needs one quick check",
                summary="Traceory could not safely tell how every file belongs in the same process.",
                warnings=[
                    "You can continue with the files that match, or review the file matching in advanced settings."
                ],
                clarification_question="Do these files describe the same work items?",
                advanced_relationships=relationship_response.suggestions,
            )

        sources = self._source_files(journey)
        mapped_sources = _propagate_case_ids(
            journey.log_ids[0], sources, relationships
        )
        return ProcessDraftResponse(
            journey_id=journey_id,
            title="Your estimated process",
            summary=(
                f"Traceory found {len(_suggest_steps(mapped_sources))} dated steps across "
                f"{len(sources)} files. Please check whether this looks right."
            ),
            stages=_suggest_steps(mapped_sources),
            warnings=_plain_relationship_warnings(relationships),
            advanced_relationships=relationships,
        )

    def suggest_steps(self, journey_id: str) -> JourneyStepPreviewResponse:
        journey, _, sources = self._mapped_sources(journey_id)
        steps = _suggest_steps(sources)
        return self.preview_steps(journey.journey_id, steps)

    def preview_steps(
        self,
        journey_id: str,
        steps: list[JourneyStep],
    ) -> JourneyStepPreviewResponse:
        _, _, sources = self._mapped_sources(journey_id)
        return _preview_steps(journey_id, steps, sources)

    def confirm_steps(self, journey_id: str, steps: list[JourneyStep]) -> JourneyRecord:
        preview = self.preview_steps(journey_id, steps)
        if len(preview.events) < 2:
            raise ValueError("Keep at least two populated journey steps.")
        journey = self.get(journey_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        updated = journey.model_copy(
            update={
                "status": "steps_confirmed",
                "confirmed_steps": steps,
                "example_journey": preview.events,
            }
        )
        return self._save_update(journey, updated)

    def mark_investigation_reviewed(self, journey_id: str) -> JourneyRecord:
        journey = self.get(journey_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        if not (journey.confirmed_relationships or journey.confirmed_relationship):
            raise ValueError("Confirm a file relationship before reviewing exceptions.")
        updated = journey.model_copy(update={"warnings_reviewed": True})
        return self._save_update(journey, updated)

    def build_event_log(self, journey_id: str) -> JourneyRecord:
        journey, relationships, sources = self._mapped_sources(journey_id)
        if journey.status not in {"steps_confirmed", "built"} or not journey.confirmed_steps:
            raise ValueError("Confirm journey steps before building the process view.")
        if journey.generated_log_id and self.logs.get_log(journey.generated_log_id):
            return journey

        rows: list[dict] = []
        source_by_id = {log.log_id: (log, frame) for log, frame in sources}
        for step in journey.confirmed_steps:
            if not step.included or step.source_log_id not in source_by_id:
                continue
            log, frame = source_by_id[step.source_log_id]
            if step.timestamp_column not in frame.columns:
                continue
            for row_index, row in frame.iterrows():
                timestamp = pd.to_datetime(row[step.timestamp_column], errors="coerce")
                case_id = str(row["__case_id__"]).strip()
                if pd.isna(timestamp) or not case_id or case_id == "nan":
                    continue
                rows.append(
                    {
                        "case_id": case_id,
                        "activity": step.activity_name,
                        "timestamp": timestamp.isoformat(),
                        "source_file": log.original_filename,
                        "source_log_id": log.log_id,
                        "source_row_number": int(row_index) + 2 if isinstance(row_index, int) else str(row_index),
                        "source_column": step.timestamp_column,
                        "relationship_status": "anchor" if log.log_id == journey.log_ids[0] else "matched",
                        "transformation_type": "confirmed_journey_step",
                    }
                )
        if not rows:
            raise ValueError("The confirmed steps did not produce any events.")

        event_frame = pd.DataFrame(rows).sort_values(
            ["case_id", "timestamp", "activity"],
            kind="stable",
        )
        finding = _first_finding(event_frame)
        generated = self.logs.save_generated_event_log(
            source_log_id=journey.log_ids[0],
            filename=f"journey_{journey_id[:8]}.csv",
            content=event_frame.to_csv(index=False).encode("utf-8"),
            transformation_type="journey_event_log",
            warnings=[
                LogValidationIssue(
                    severity="info",
                    code="journey_provenance",
                    message="Generated from user-confirmed files, relationship, and steps.",
                )
            ],
        )
        self.logs.save_process_context(
            generated.log_id,
            LogProcessContext(
                summary=(
                    f"Journey built from {len(sources)} connected files using "
                    f"{len(relationships)} confirmed relationships and user-confirmed steps."
                ),
                suggested_kpis=[],
            ),
        )
        updated = journey.model_copy(
            update={
                "status": "built",
                "generated_log_id": generated.log_id,
                "first_finding": finding,
            }
        )
        return self._save_update(journey, updated)

    def _source_files(self, journey: JourneyRecord):
        logs = [self.logs.get_log(log_id) for log_id in journey.log_ids]
        if any(log is None for log in logs):
            raise LookupError("A file used by this journey is no longer available.")
        return [
            (log, read_event_log(Path(log.stored_path)))
            for log in logs
            if log is not None
        ]

    def _save_update(
        self,
        previous: JourneyRecord,
        updated: JourneyRecord,
    ) -> JourneyRecord:
        self.history.set(previous.journey_id, previous.model_dump(mode="json"))
        updated = updated.model_copy(update={"undo_available": True})
        self.store.set(updated.journey_id, updated.model_dump(mode="json"))
        return updated

    def _mapped_sources(self, journey_id: str):
        journey = self.get(journey_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        relationships = journey.confirmed_relationships or (
            [journey.confirmed_relationship] if journey.confirmed_relationship else []
        )
        if not relationships:
            raise ValueError("Confirm a file relationship before building steps.")
        logs = [self.logs.get_log(log_id) for log_id in journey.log_ids]
        if any(log is None for log in logs):
            raise LookupError("A file used by this journey is no longer available.")
        sources = [
            (log, read_event_log(Path(log.stored_path)))
            for log in logs
            if log is not None
        ]
        return journey, relationships, _propagate_case_ids(
            journey.log_ids[0], sources, relationships
        )


def _preview_steps(
    journey_id: str,
    steps: list[JourneyStep],
    sources,
) -> JourneyStepPreviewResponse:
    case_counts: dict[str, int] = {}
    for _, frame in sources:
        for case_id in frame["__case_id__"].dropna().astype(str).unique():
            case_counts[case_id] = case_counts.get(case_id, 0) + 1
    case_id = next(
        (item for item, count in sorted(case_counts.items()) if count >= 2),
        None,
    )
    if case_id is None:
        return JourneyStepPreviewResponse(
            journey_id=journey_id,
            case_id=None,
            steps=steps,
            events=[],
            warnings=["No matched business object is available for preview."],
        )

    events: list[JourneyStepEvent] = []
    source_by_id = {log.log_id: frame for log, frame in sources}
    for step in steps:
        if not step.included or step.source_log_id not in source_by_id:
            continue
        frame = source_by_id[step.source_log_id]
        if step.timestamp_column not in frame.columns:
            continue
        matching = frame[frame["__case_id__"].map(lambda value: str(value) == case_id)]
        for row_number, (_, row) in enumerate(matching.iterrows(), 1):
            timestamp = pd.to_datetime(row[step.timestamp_column], errors="coerce")
            if pd.isna(timestamp):
                continue
            events.append(
                JourneyStepEvent(
                    step_id=step.step_id,
                    activity_name=step.activity_name,
                    timestamp=timestamp.isoformat(),
                    source_filename=step.source_filename,
                    source_row_number=row_number,
                )
            )
    order = {step.step_id: index for index, step in enumerate(steps)}
    events.sort(key=lambda event: (event.timestamp, order.get(event.step_id, 999)))
    return JourneyStepPreviewResponse(
        journey_id=journey_id,
        case_id=str(case_id),
        steps=steps,
        events=events,
        warnings=[] if events else ["The selected steps contain no dates for the example object."],
    )


def _suggest_steps(sources) -> list[JourneyStep]:
    steps: list[JourneyStep] = []
    for log, frame in sources:
        for column in _timestamp_columns(frame):
            steps.append(
                JourneyStep(
                    step_id=hashlib.sha256(f"{log.log_id}:{column}".encode()).hexdigest()[:12],
                    source_log_id=log.log_id,
                    source_filename=log.original_filename,
                    timestamp_column=column,
                    activity_name=_contextual_activity_name(log.original_filename, column),
                )
            )
    shared_case_ids = _shared_case_ids(sources)
    steps.sort(key=lambda step: _median_mapped_timestamp(step, sources, shared_case_ids))
    return steps


def _contextual_activity_name(filename: str, column: str) -> str:
    activity = _activity_name(column)
    if activity.casefold() not in {"created", "updated", "completed", "attempted", "confirmed"}:
        return activity
    source = Path(filename).stem.replace("_", " ").replace("-", " ").strip()
    return f"{source.title()}: {activity}"


def _plain_relationship_warnings(
    relationships: list[RelationshipSuggestion],
) -> list[str]:
    warnings: list[str] = []
    for relationship in relationships:
        if relationship.unmatched_left_distinct_count:
            warnings.append(
                f"{relationship.unmatched_left_distinct_count} values in "
                f"{relationship.left_filename} could not be matched to "
                f"{relationship.right_filename}. They remain available for review."
            )
        if relationship.unmatched_right_distinct_count:
            warnings.append(
                f"{relationship.unmatched_right_distinct_count} values in "
                f"{relationship.right_filename} could not be matched to "
                f"{relationship.left_filename}. They remain available for review."
            )
    return warnings


def _match_recipe_sources(recipe: JourneyRecipe, sources):
    if len(recipe.sources) != len(sources):
        return {}, [f"Expected {len(recipe.sources)} files, received {len(sources)}."]
    available = set(range(len(sources)))
    source_map: dict[int, int] = {}
    reasons: list[str] = []
    for expected in sorted(recipe.sources, key=lambda item: item.source_index):
        candidates = [
            index
            for index in available
            if set(expected.required_columns) <= set(sources[index][1].columns)
        ]
        if len(candidates) > 1:
            same_name = [
                index
                for index in candidates
                if sources[index][0].original_filename == expected.filename
            ]
            candidates = same_name or candidates
        if len(candidates) != 1:
            reasons.append(
                f"Could not safely match the file requiring: {', '.join(expected.required_columns)}."
            )
            continue
        source_map[expected.source_index] = candidates[0]
        available.remove(candidates[0])
    if reasons:
        return source_map, reasons

    for relationship in recipe.relationships:
        left_log, left = sources[source_map[relationship.left_source_index]]
        right_log, right = sources[source_map[relationship.right_source_index]]
        if _find_relationship(
            left_log,
            left,
            right_log,
            right,
            relationship.left_column,
            relationship.right_column,
        ) is None:
            reasons.append(
                f"{relationship.left_column} and {relationship.right_column} no longer share enough values."
            )
    for step in recipe.steps:
        _, frame = sources[source_map[step.source_index]]
        if step.timestamp_column not in _timestamp_columns(frame):
            reasons.append(f"{step.timestamp_column} is no longer a usable date column.")
    return source_map, reasons


def _find_relationship(
    left_log,
    left: pd.DataFrame,
    right_log,
    right: pd.DataFrame,
    left_column: str,
    right_column: str,
) -> RelationshipSuggestion | None:
    limit = max(1, len(left.columns) * len(right.columns))
    return next(
        (
            item
            for item in _relationship_suggestions(
                left_log,
                left,
                right_log,
                right,
                limit=limit,
            )
            if item.left_column == left_column and item.right_column == right_column
        ),
        None,
    )


def _file_summary(log, frame: pd.DataFrame) -> JourneyFileSummary:
    stem = Path(log.original_filename).stem
    words = [
        word
        for word in stem.replace("-", "_").split("_")
        if word and not word.isdigit()
    ]
    return JourneyFileSummary(
        log_id=log.log_id,
        filename=log.original_filename,
        row_count=len(frame),
        column_count=len(frame.columns),
        columns=[str(column) for column in frame.columns],
        likely_role=(" ".join(words).title() or "Business data"),
        date_columns=_timestamp_columns(frame),
    )


def _recommended_relationships(
    log_ids: list[str],
    suggestions: list[RelationshipSuggestion],
) -> list[str]:
    best_by_pair: dict[frozenset[str], RelationshipSuggestion] = {}
    for suggestion in suggestions:
        pair = frozenset((suggestion.left_log_id, suggestion.right_log_id))
        current = best_by_pair.get(pair)
        if current is None or _relationship_score(suggestion) > _relationship_score(current):
            best_by_pair[pair] = suggestion

    connected = {log_ids[0]}
    selected: list[str] = []
    while len(connected) < len(log_ids):
        candidates = [
            suggestion
            for suggestion in best_by_pair.values()
            if (suggestion.left_log_id in connected) != (suggestion.right_log_id in connected)
        ]
        if not candidates:
            break
        best = max(candidates, key=_relationship_score)
        selected.append(best.suggestion_id)
        connected.update((best.left_log_id, best.right_log_id))
    return selected


def _relationship_score(suggestion: RelationshipSuggestion) -> tuple[int, float, int]:
    return (
        _identifier_name_score(suggestion.left_column)
        + _identifier_name_score(suggestion.right_column),
        min(suggestion.left_match_rate, suggestion.right_match_rate),
        suggestion.matched_distinct_count,
    )


def _all_files_connected(
    log_ids: list[str],
    relationships: list[RelationshipSuggestion],
) -> bool:
    connected = {log_ids[0]}
    changed = True
    while changed:
        changed = False
        for relationship in relationships:
            if relationship.left_log_id in connected or relationship.right_log_id in connected:
                before = len(connected)
                connected.update((relationship.left_log_id, relationship.right_log_id))
                changed = changed or len(connected) > before
    return set(log_ids) <= connected


def _propagate_case_ids(anchor_log_id, sources, relationships):
    frames = {log.log_id: frame.copy() for log, frame in sources}
    anchor_relationship = next(
        relationship
        for relationship in relationships
        if anchor_log_id in (relationship.left_log_id, relationship.right_log_id)
    )
    anchor_column = (
        anchor_relationship.left_column
        if anchor_relationship.left_log_id == anchor_log_id
        else anchor_relationship.right_column
    )
    frames[anchor_log_id]["__case_id__"] = (
        frames[anchor_log_id][anchor_column].astype("string").str.strip().replace("", pd.NA)
    )
    connected = {anchor_log_id}
    while len(connected) < len(frames):
        changed = False
        for relationship in relationships:
            if relationship.left_log_id in connected and relationship.right_log_id not in connected:
                source_id, source_column = relationship.left_log_id, relationship.left_column
                target_id, target_column = relationship.right_log_id, relationship.right_column
            elif relationship.right_log_id in connected and relationship.left_log_id not in connected:
                source_id, source_column = relationship.right_log_id, relationship.right_column
                target_id, target_column = relationship.left_log_id, relationship.left_column
            else:
                continue
            case_by_value = _case_id_index(
                frames[source_id], source_column
            )
            frames[target_id]["__case_id__"] = frames[target_id][target_column].map(
                lambda value: case_by_value.get(_normalize(value), pd.NA)
            )
            connected.add(target_id)
            changed = True
        if not changed:
            break
    return [(log, frames[log.log_id]) for log, _ in sources]


def _case_id_index(frame: pd.DataFrame, column: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for value, case_id in zip(frame[column], frame["__case_id__"], strict=False):
        key = _normalize(value)
        if key and pd.notna(case_id):
            result.setdefault(key, str(case_id))
    return result


def _relationship_suggestions(
    left_log,
    left: pd.DataFrame,
    right_log,
    right: pd.DataFrame,
    *,
    limit: int = 5,
):
    candidates: list[
        tuple[tuple[int, float, int, str, str], RelationshipSuggestion]
    ] = []
    for left_column in _identifier_columns(left):
        left_values = _value_index(left[left_column])
        for right_column in _identifier_columns(right):
            right_values = _value_index(right[right_column])
            shared = set(left_values) & set(right_values)
            if len(shared) < 2:
                continue
            left_rate = len(shared) / len(left_values)
            right_rate = len(shared) / len(right_values)
            if max(left_rate, right_rate) < 0.2:
                continue

            left_duplicates = sum(max(0, len(rows) - 1) for rows in left_values.values())
            right_duplicates = sum(max(0, len(rows) - 1) for rows in right_values.values())
            cardinality = _cardinality(left_values, right_values, shared)
            if cardinality == "many_to_many":
                continue
            suggestion = RelationshipSuggestion(
                suggestion_id=hashlib.sha256(
                    f"{left_log.log_id}:{left_column}:{right_log.log_id}:{right_column}".encode()
                ).hexdigest()[:12],
                left_log_id=left_log.log_id,
                right_log_id=right_log.log_id,
                left_filename=left_log.original_filename,
                right_filename=right_log.original_filename,
                left_column=str(left_column),
                right_column=str(right_column),
                left_row_count=len(left),
                right_row_count=len(right),
                matched_distinct_count=len(shared),
                left_match_rate=round(left_rate, 4),
                right_match_rate=round(right_rate, 4),
                unmatched_left_distinct_count=len(left_values) - len(shared),
                unmatched_right_distinct_count=len(right_values) - len(shared),
                duplicate_left_rows=left_duplicates,
                duplicate_right_rows=right_duplicates,
                cardinality=cardinality,
                sample_matches=[left_values[key][0] for key in sorted(shared)[:5]],
                unmatched_left_examples=[
                    left_values[key][0] for key in sorted(set(left_values) - shared)[:5]
                ],
                unmatched_right_examples=[
                    right_values[key][0] for key in sorted(set(right_values) - shared)[:5]
                ],
                rationale=[
                    f"{len(shared)} distinct values appear in both columns.",
                    f"{left_rate:.1%} of {left_log.original_filename} identifiers have a match.",
                    _cardinality_explanation(cardinality),
                ],
            )
            score = (
                _identifier_name_score(left_column) + _identifier_name_score(right_column),
                min(left_rate, right_rate),
                len(shared),
                str(left_column),
                str(right_column),
            )
            candidates.append((score, suggestion))
    return [
        item
        for _, item in sorted(candidates, key=lambda pair: pair[0], reverse=True)[:limit]
    ]


def _identifier_columns(frame: pd.DataFrame) -> list[str]:
    columns: list[str] = []
    for column in frame.columns:
        series = frame[column].dropna()
        if (
            series.empty
            or _is_non_identifier_column(str(column))
            or pd.api.types.is_datetime64_any_dtype(series)
            or (
                pd.api.types.is_numeric_dtype(series)
                and _identifier_name_score(str(column)) == 0
            )
        ):
            continue
        distinct = series.astype(str).str.strip().replace("", pd.NA).dropna().nunique()
        if distinct >= 2 and distinct / len(series) >= 0.5:
            columns.append(str(column))
    return columns


def _identifier_name_score(column: str) -> int:
    name = column.casefold().replace("_", " ").replace("-", " ")
    return sum(hint in name.split() for hint in _IDENTIFIER_HINTS)


def _is_non_identifier_column(column: str) -> bool:
    name = column.casefold().replace("_", " ").replace("-", " ")
    return any(hint in name.split() for hint in _NON_IDENTIFIER_HINTS)


def _value_index(series: pd.Series) -> dict[str, list[str]]:
    values: dict[str, list[str]] = {}
    for raw in series.dropna():
        display = str(raw).strip()
        if not display:
            continue
        values.setdefault(display.casefold(), []).append(display)
    return values


def _normalized_values(series: pd.Series) -> dict[str, list[str]]:
    values: dict[str, list[str]] = {}
    for raw in series.dropna():
        key = _normalize(raw)
        if key:
            values.setdefault(key, []).append(str(raw).strip())
    return values


def _normalize(value) -> str:
    if pd.isna(value):
        return ""
    return str(value).strip().casefold()


def _timestamp_columns(frame: pd.DataFrame) -> list[str]:
    columns: list[str] = []
    for column in frame.columns:
        series = frame[column].dropna()
        if series.empty:
            continue
        if not (
            pd.api.types.is_datetime64_any_dtype(series)
            or any(word in str(column).casefold() for word in ("date", "time", " at"))
        ):
            continue
        parsed = pd.to_datetime(series, errors="coerce")
        if parsed.notna().mean() >= 0.8:
            columns.append(str(column))
    return columns


def _activity_name(column: str) -> str:
    name = column.replace("_", " ").strip()
    if name.casefold().endswith(" at"):
        name = name[:-3]
    return name


def _shared_case_ids(sources) -> set[str]:
    counts: dict[str, int] = {}
    for _, frame in sources:
        for case_id in frame["__case_id__"].dropna().astype(str).unique():
            counts[case_id] = counts.get(case_id, 0) + 1
    return {case_id for case_id, count in counts.items() if count >= 2}


def _median_mapped_timestamp(
    step: JourneyStep,
    sources,
    shared_case_ids: set[str],
) -> int:
    frame = next(
        frame
        for log, frame in sources
        if log.log_id == step.source_log_id
    )
    parsed = pd.to_datetime(
        frame.loc[
            frame["__case_id__"].astype(str).isin(shared_case_ids),
            step.timestamp_column,
        ],
        errors="coerce",
    ).dropna()
    return int(parsed.astype("int64").median()) if not parsed.empty else 2**63 - 1


def _cardinality(left, right, shared: set[str]) -> str:
    left_many = any(len(left[key]) > 1 for key in shared)
    right_many = any(len(right[key]) > 1 for key in shared)
    if left_many and right_many:
        return "many_to_many"
    if left_many:
        return "many_to_one"
    if right_many:
        return "one_to_many"
    return "one_to_one"


def _cardinality_explanation(cardinality: str) -> str:
    return {
        "one_to_one": "Each shared identifier appears once in both files.",
        "one_to_many": "One left-side record can match multiple right-side rows.",
        "many_to_one": "Multiple left-side rows can match one right-side record.",
        "many_to_many": "Identifiers repeat on both sides; review before continuing.",
    }[cardinality]


def _first_finding(events: pd.DataFrame) -> str:
    ordered = events.copy()
    ordered["timestamp"] = pd.to_datetime(ordered["timestamp"])
    ordered["next_activity"] = ordered.groupby("case_id")["activity"].shift(-1)
    ordered["next_timestamp"] = ordered.groupby("case_id")["timestamp"].shift(-1)
    ordered["waiting_seconds"] = (
        ordered["next_timestamp"] - ordered["timestamp"]
    ).dt.total_seconds()
    transitions = (
        ordered.dropna(subset=["next_activity", "waiting_seconds"])
        .groupby(["activity", "next_activity"])["waiting_seconds"]
        .agg(["mean", "count"])
        .reset_index()
    )
    if transitions.empty:
        return "The confirmed journey contains events, but no direct transition could be measured."
    row = transitions.sort_values(["mean", "count"], ascending=False).iloc[0]
    hours = float(row["mean"]) / 3600
    return (
        f"Longest average wait: {row['activity']} → {row['next_activity']} "
        f"({hours:.1f} hours across {int(row['count'])} transitions)."
    )
