from datetime import UTC, datetime
import hashlib
from itertools import combinations
from numbers import Real
from pathlib import Path
import re
from uuid import uuid4

import pandas as pd

from pi_schemas.data_relationship import RelationshipHypothesis
from process_app.config import settings
from process_app.schemas.api_journeys import (
    JourneyCreateRequest,
    JourneyBuildRequest,
    JourneyAttributeMapping,
    JourneyAttributeMappingRequest,
    JourneyFileSummary,
    FindingReviewRecord,
    ProcessCandidate,
    ProcessDataGap,
    ProcessDraftResponse,
    JourneyRecipe,
    JourneyRecipeCompatibility,
    JourneyRecipeRelationship,
    JourneyRecipeSource,
    JourneyRecipeStep,
    JourneyRecord,
    KnowledgeGraphEdge,
    KnowledgeGraphNode,
    KnowledgeGraphResponse,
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
from tools.business_file_tools import validate_business_relationship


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
        if len(request.log_ids) == 1:
            log_id = request.log_ids[0]
            existing = self.get_by_generated_log(log_id)
            if existing:
                return existing
            log = self.logs.get_log(log_id)
            record = JourneyRecord(
                journey_id=uuid4().hex,
                log_ids=[log_id],
                goal=request.goal,
                case_label=(log.process_context.case_label if log and log.process_context else None) or request.case_label,
                anchor_log_id=log_id,
                created_at=datetime.now(UTC),
                status="built",
                generated_log_id=log_id,
            )
            self.store.set(record.journey_id, record.model_dump(mode="json"))
            return record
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

    def get_by_generated_log(self, generated_log_id: str) -> JourneyRecord | None:
        for payload in self.store.all().values():
            if payload.get("generated_log_id") == generated_log_id:
                return JourneyRecord(**payload)
        return None

    def save_finding_review(
        self,
        journey_id: str,
        review: FindingReviewRecord,
    ) -> JourneyRecord:
        journey = self.get(journey_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        reviews = {**journey.finding_reviews, review.finding_id: review}
        updated = journey.model_copy(update={"finding_reviews": reviews})
        self.store.set(journey_id, updated.model_dump(mode="json"))
        return updated

    def clear_finding_review(self, journey_id: str, finding_id: str) -> JourneyRecord:
        journey = self.get(journey_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        reviews = {key: value for key, value in journey.finding_reviews.items() if key != finding_id}
        updated = journey.model_copy(update={"finding_reviews": reviews})
        self.store.set(journey_id, updated.model_dump(mode="json"))
        return updated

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
            if step.activity_column:
                required_columns[index].add(step.activity_column)
            recipe_steps.append(
                JourneyRecipeStep(
                    source_index=index,
                    timestamp_column=step.timestamp_column,
                    activity_name=step.activity_name,
                    activity_column=step.activity_column,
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
            anchor_source_index=source_index.get(
                journey.anchor_log_id or journey.log_ids[0],
                0,
            ),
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
        anchor_log_id = sources[source_map[recipe.anchor_source_index]][0].log_id
        mapped_sources = _propagate_case_ids(anchor_log_id, sources, relationships)
        steps = [
            JourneyStep(
                step_id=hashlib.sha256(
                    f"{sources[source_map[item.source_index]][0].log_id}:{item.timestamp_column}".encode()
                ).hexdigest()[:12],
                source_log_id=sources[source_map[item.source_index]][0].log_id,
                source_filename=sources[source_map[item.source_index]][0].original_filename,
                timestamp_column=item.timestamp_column,
                activity_name=item.activity_name,
                activity_column=item.activity_column,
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
                "anchor_log_id": anchor_log_id,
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
        active_logs = [
            log
            for log in logs
            if log is not None and journey.source_purposes.get(log.log_id) != "excluded"
        ]
        source_fingerprints = {
            log.log_id: _source_fingerprint(log)
            for log in active_logs
        }
        if journey.relationship_suggestion_source_fingerprints == source_fingerprints:
            cached = journey.relationship_suggestion_cache
            if cached:
                return RelationshipSuggestionsResponse.model_validate(cached)
        sources = [
            (log, self.logs.read_frame(log))
            for log in active_logs
        ]
        candidates = [
            suggestion
            for (left_log, left), (right_log, right) in combinations(sources, 2)
            for suggestion in _relationship_suggestions(
                left_log,
                left,
                right_log,
                right,
                limit=3,
                include_many_to_many=True,
            )
        ]
        unsafe_suggestions = [
            item for item in candidates if item.cardinality == "many_to_many"
        ]
        suggestions = [
            item for item in candidates if item.cardinality != "many_to_many"
        ]
        known_ids = {item.suggestion_id for item in suggestions}
        suggestions.extend(
            item
            for item in journey.assisted_relationships
            if item.suggestion_id not in known_ids
        )
        suggestions.sort(
            key=lambda item: (
                min(item.left_match_rate, item.right_match_rate),
                item.matched_distinct_count,
            ),
            reverse=True,
        )
        warnings = [] if suggestions else ["No reliable shared identifier was found."]
        if not suggestions and any(_has_unconfirmed_columns(log) for log, _ in sources):
            warnings.append(
                "Unnamed columns cannot be connected safely. Add clear column "
                "labels to identify the shared business ID."
            )
        if unsafe_suggestions:
            warnings.append(
                f"{len(unsafe_suggestions)} possible connection(s) were not offered "
                "because identifiers repeat in both files and could duplicate cases."
            )
        active_log_ids = [log.log_id for log in active_logs]
        recommended_ids = _recommended_relationships(active_log_ids, suggestions)
        recommended = [
            item for item in suggestions if item.suggestion_id in recommended_ids
        ]
        response = RelationshipSuggestionsResponse(
            journey_id=journey_id,
            files=[_file_summary(log, frame) for log, frame in sources],
            suggestions=suggestions,
            unsafe_suggestions=unsafe_suggestions,
            recommended_suggestion_ids=recommended_ids,
            recommended_anchor_log_id=(
                _recommended_anchor_log_id(journey, sources, recommended)
                if sources and recommended
                else None
            ),
            warnings=warnings,
        )
        self.store.set(
            journey_id,
            journey.model_copy(
                update={
                    "relationship_suggestion_cache": response.model_dump(mode="json"),
                    "relationship_suggestion_source_fingerprints": source_fingerprints,
                }
            ).model_dump(mode="json"),
        )
        return response

    def validate_relationship_hypotheses(
        self,
        journey_id: str,
        hypotheses: list[RelationshipHypothesis],
    ) -> list[RelationshipSuggestion]:
        """Persist only AI hypotheses supported by actual source values."""
        journey = self.get(journey_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        logs = {log_id: self.logs.get_log(log_id) for log_id in journey.log_ids}
        validated: dict[str, RelationshipSuggestion] = {}
        for hypothesis in hypotheses[:12]:
            left_log = logs.get(hypothesis.left_log_id)
            right_log = logs.get(hypothesis.right_log_id)
            if left_log is None or right_log is None or left_log.log_id == right_log.log_id:
                continue
            try:
                evidence = validate_business_relationship(
                    left_log.stored_path,
                    hypothesis.left_column,
                    right_log.stored_path,
                    hypothesis.right_column,
                )
            except (KeyError, OSError, ValueError):
                continue
            if not evidence["supported"]:
                continue
            suggestion_id = hashlib.sha256(
                f"{left_log.log_id}:{hypothesis.left_column}:{right_log.log_id}:{hypothesis.right_column}".encode()
            ).hexdigest()[:12]
            validated[suggestion_id] = RelationshipSuggestion(
                suggestion_id=suggestion_id,
                left_log_id=left_log.log_id,
                right_log_id=right_log.log_id,
                left_filename=left_log.original_filename,
                right_filename=right_log.original_filename,
                left_column=hypothesis.left_column,
                right_column=hypothesis.right_column,
                left_row_count=evidence["left_row_count"],
                right_row_count=evidence["right_row_count"],
                matched_distinct_count=evidence["matched_distinct_count"],
                left_match_rate=evidence["left_match_rate"],
                right_match_rate=evidence["right_match_rate"],
                unmatched_left_distinct_count=evidence["unmatched_left_distinct_count"],
                unmatched_right_distinct_count=evidence["unmatched_right_distinct_count"],
                duplicate_left_rows=evidence["duplicate_left_rows"],
                duplicate_right_rows=evidence["duplicate_right_rows"],
                cardinality=evidence["cardinality"],
                sample_matches=evidence["sample_matches"],
                unmatched_left_examples=[],
                unmatched_right_examples=[],
                rationale=[
                    hypothesis.rationale or "AI proposed this relationship for validation.",
                    evidence["reason"],
                ],
            )
        combined = {item.suggestion_id: item for item in journey.assisted_relationships}
        combined.update(validated)
        updated = journey.model_copy(update={"assisted_relationships": list(combined.values())})
        self.store.set(journey_id, updated.model_dump(mode="json"))
        return list(validated.values())

    def confirm(
        self,
        journey_id: str,
        suggestion_ids: list[str],
        *,
        rejected_suggestion_ids: list[str] | None = None,
        anchor_log_id: str | None = None,
    ) -> JourneyRecord:
        journey = self.get(journey_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        available = {
            item.suggestion_id: item
            for item in self.suggest_relationships(journey_id).suggestions
        }
        selected_ids = list(dict.fromkeys(suggestion_ids))
        rejected_ids = list(dict.fromkeys(rejected_suggestion_ids or []))
        if set(selected_ids) & set(rejected_ids):
            raise ValueError("A connection cannot be both used and rejected.")
        if any(item not in available for item in selected_ids + rejected_ids):
            raise ValueError("Relationship suggestion is no longer available.")
        sources = self._source_files(journey)
        source_by_id = {log.log_id: (log, frame) for log, frame in sources}
        selected = [
            _revalidate_relationship(available[item], source_by_id)
            for item in selected_ids
        ]
        rejected = [available[item] for item in rejected_ids]
        if any(item is None for item in selected):
            raise ValueError("Relationship suggestion is no longer available.")
        selected = [item for item in selected if item is not None]
        if not selected:
            raise ValueError("Relationship suggestion is no longer available.")
        selected_pairs = [
            frozenset((item.left_log_id, item.right_log_id)) for item in selected
        ]
        if len(selected_pairs) != len(set(selected_pairs)):
            raise ValueError("Choose only one connection between the same two files.")
        if not _all_files_connected(journey.log_ids, selected):
            raise ValueError("Connect every file to the first file before continuing.")
        anchor_log_id = anchor_log_id or _recommended_anchor_log_id(
            journey,
            sources,
            selected,
        )
        if anchor_log_id not in journey.log_ids:
            raise ValueError("Choose a main file from this journey.")
        if not any(
            anchor_log_id in (item.left_log_id, item.right_log_id)
            for item in selected
        ):
            raise ValueError("The main file must use one of the confirmed connections.")
        updated = journey.model_copy(
            update={
                "status": "relationship_confirmed",
                "confirmed_relationship": selected[0],
                "confirmed_relationships": selected,
                "rejected_relationships": rejected,
                "anchor_log_id": anchor_log_id,
            }
        )
        return self._save_update(journey, updated)

    def process_draft(self, journey_id: str) -> ProcessDraftResponse:
        journey = self.get(journey_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        relationship_response = self.suggest_relationships(journey_id)
        sources = self._source_files(journey)
        active_sources = [item for item in sources if journey.source_purposes.get(item[0].log_id) != "excluded"]
        active_ids = [log.log_id for log, _ in active_sources]
        active_journey = journey.model_copy(update={"log_ids": active_ids})
        candidates = _process_candidates(
            active_journey,
            active_sources,
            [item for item in relationship_response.suggestions if item.left_log_id in active_ids and item.right_log_id in active_ids],
        )
        if not candidates:
            return ProcessDraftResponse(
                journey_id=journey_id,
                title="No files selected",
                summary="Choose at least two files to find a supported process.",
                warnings=["Every uploaded file is currently excluded."],
                candidates=[],
                selected_candidate_id=None,
                files=[_file_summary(log, frame) for log, frame in sources],
                source_purposes=journey.source_purposes,
            )
        selected = candidates[0]
        if selected.status != "ready":
            return ProcessDraftResponse(
                journey_id=journey_id,
                title=selected.title,
                summary=selected.summary,
                stages=selected.stages,
                warnings=[gap.message for gap in selected.gaps],
                clarification_question=selected.gaps[0].message if selected.gaps else None,
                advanced_relationships=relationship_response.suggestions,
                candidates=candidates,
                selected_candidate_id=selected.candidate_id,
                files=[_file_summary(log, frame) for log, frame in sources],
                source_purposes=journey.source_purposes,
            )

        excluded_count = len(journey.log_ids) - len(selected.source_log_ids)
        warnings = _plain_relationship_warnings(selected.relationships)
        if excluded_count:
            warnings.append(
                f"{excluded_count} file(s) are not part of this process candidate."
            )
        return ProcessDraftResponse(
            journey_id=journey_id,
            title=selected.title,
            summary=selected.summary,
            stages=selected.stages,
            warnings=warnings,
            advanced_relationships=relationship_response.suggestions,
            candidates=candidates,
            selected_candidate_id=selected.candidate_id,
            files=[_file_summary(log, frame) for log, frame in sources],
            source_purposes=journey.source_purposes,
        )

    def knowledge_graph(self, journey_id: str) -> KnowledgeGraphResponse:
        draft = self.process_draft(journey_id)
        nodes: dict[str, KnowledgeGraphNode] = {}
        edges: dict[str, KnowledgeGraphEdge] = {}
        for candidate in draft.candidates:
            process_id = f"process:{candidate.candidate_id}"
            nodes[process_id] = KnowledgeGraphNode(
                node_id=process_id,
                label=candidate.title,
                kind="process",
                status=candidate.status,
                evidence_score=candidate.completeness_score,
            )
            for log_id, filename in zip(
                candidate.source_log_ids,
                candidate.source_filenames,
                strict=True,
            ):
                file_id = f"file:{log_id}"
                nodes[file_id] = KnowledgeGraphNode(
                    node_id=file_id,
                    label=filename,
                    kind="file",
                    status="validated",
                )
                edge_id = f"support:{candidate.candidate_id}:{log_id}"
                edges[edge_id] = KnowledgeGraphEdge(
                    edge_id=edge_id,
                    source=process_id,
                    target=file_id,
                    kind="supported_by",
                    label="supports",
                )
            for relationship in candidate.relationships:
                edge_id = f"relationship:{relationship.suggestion_id}"
                edges[edge_id] = KnowledgeGraphEdge(
                    edge_id=edge_id,
                    source=f"file:{relationship.left_log_id}",
                    target=f"file:{relationship.right_log_id}",
                    kind="validated_relationship",
                    label=f"{relationship.left_column} = {relationship.right_column}",
                )
            for index, gap in enumerate(candidate.gaps):
                gap_id = f"gap:{candidate.candidate_id}:{index}"
                nodes[gap_id] = KnowledgeGraphNode(
                    node_id=gap_id,
                    label=gap.message,
                    kind="missing_data",
                    status="needs_data",
                )
                edges[gap_id] = KnowledgeGraphEdge(
                    edge_id=gap_id,
                    source=process_id,
                    target=gap_id,
                    kind="missing",
                    label="needs",
                )
        return KnowledgeGraphResponse(
            journey_id=journey_id,
            nodes=list(nodes.values()),
            edges=list(edges.values()),
            selected_candidate_id=draft.selected_candidate_id,
        )

    def suggest_steps(self, journey_id: str) -> JourneyStepPreviewResponse:
        journey, relationships, sources = self._mapped_sources(journey_id)
        steps = _suggest_steps(
            _event_sources(
                journey.anchor_log_id
                or _recommended_anchor_log_id(journey, sources, relationships),
                sources,
                relationships,
            )
        )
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
        source_fingerprints = {
            log.log_id: _source_fingerprint(log) for log, _ in sources
        }
        if (
            journey.generated_log_id
            and self.logs.get_log(journey.generated_log_id)
            and journey.built_source_fingerprints == source_fingerprints
        ):
            return journey

        anchor_log_id = journey.anchor_log_id or journey.log_ids[0]
        event_frames: list[pd.DataFrame] = []
        source_by_id = {log.log_id: (log, frame) for log, frame in sources}
        for step_order, step in enumerate(journey.confirmed_steps):
            if not step.included or step.source_log_id not in source_by_id:
                continue
            log, frame = source_by_id[step.source_log_id]
            if step.timestamp_column not in frame.columns:
                continue
            timestamps = pd.to_datetime(frame[step.timestamp_column], errors="coerce")
            case_ids = frame["__case_id__"].astype("string").str.strip()
            valid = timestamps.notna() & case_ids.notna() & case_ids.ne("") & case_ids.ne("nan")
            if not valid.any():
                continue
            selected = frame.loc[valid]
            activities = pd.Series(step.activity_name, index=selected.index, dtype="string")
            if step.activity_column and step.activity_column in selected.columns:
                values = selected[step.activity_column].astype("string").str.strip()
                present = values.notna() & values.ne("")
                base, separator, lifecycle = step.activity_name.partition(":")
                display = values.str.replace(r"\.0$", "", regex=True)
                activities.loc[present] = base + " " + display.loc[present] + separator + lifecycle
            source_rows = [
                int(index) + log.source_row_offset if isinstance(index, int) else str(index)
                for index in selected.index
            ]
            event_frames.append(
                pd.DataFrame(
                    {
                        "case_id": case_ids.loc[valid].astype(str).tolist(),
                        "activity": activities.astype(str).tolist(),
                        "timestamp": [value.isoformat() for value in timestamps.loc[valid]],
                        "source_file": log.original_filename,
                        "source_log_id": log.log_id,
                        "source_row_number": source_rows,
                        "source_column": step.timestamp_column,
                        "relationship_status": "anchor" if log.log_id == anchor_log_id else "matched",
                        "transformation_type": "confirmed_journey_step",
                        "_step_order": step_order,
                        "_source_order": range(len(selected)),
                    }
                )
            )
        if not event_frames:
            raise ValueError("The confirmed steps did not produce any events.")

        event_frame = pd.concat(event_frames, ignore_index=True).sort_values(
            ["case_id", "timestamp", "_step_order", "_source_order"],
            kind="stable",
        ).drop(columns=["_step_order", "_source_order"])
        attribute_provenance = self._enrich_attributes(journey, event_frame, sources)
        finding = _first_finding(event_frame)
        generated = self.logs.save_generated_event_log(
            source_log_id=anchor_log_id,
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
                summary=_generated_process_summary(
                    event_frame,
                    sources,
                    relationships,
                    journey.confirmed_steps,
                    journey.attribute_mappings,
                ),
                language="English",
                suggested_kpis=[],
            ),
        )
        if attribute_provenance:
            generated_payload = self.logs.store.get(generated.log_id) or {}
            generated_payload["attribute_provenance"] = attribute_provenance
            self.logs.store.set(generated.log_id, generated_payload)
        updated = journey.model_copy(
            update={
                "status": "built",
                "generated_log_id": generated.log_id,
                "first_finding": finding,
                "built_source_fingerprints": source_fingerprints,
            }
        )
        return self._save_update(journey, updated)

    def set_source_purpose(self, journey_id: str, log_id: str, purpose: str) -> JourneyRecord:
        journey = self.get(journey_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        if log_id not in journey.log_ids:
            raise ValueError("Choose a file that belongs to this journey.")
        purposes = dict(journey.source_purposes)
        purposes[log_id] = purpose
        mappings = (
            journey.attribute_mappings
            if purpose == "descriptive_attributes"
            else [item for item in journey.attribute_mappings if item.source_log_id != log_id]
        )
        return self._save_update(
            journey,
            journey.model_copy(
                update={
                    "source_purposes": purposes,
                    "attribute_mappings": mappings,
                    "status": "review_relationships",
                    "confirmed_relationship": None,
                    "confirmed_relationships": [],
                    "confirmed_steps": [],
                    "example_journey": [],
                    "generated_log_id": None,
                    "first_finding": None,
                    "built_source_fingerprints": {},
                }
            ),
        )

    def validate_attribute_mapping(self, journey_id: str, request: JourneyAttributeMappingRequest) -> JourneyRecord:
        journey = self.get(journey_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        stored_journey = journey
        if journey.confirmed_relationships or journey.confirmed_relationship:
            journey, _, sources = self._mapped_sources(journey_id)
            anchor_log_id = journey.anchor_log_id
        else:
            source_log_ids = list(dict.fromkeys(request.source_log_ids))
            if len(source_log_ids) < 2 or not set(source_log_ids) <= set(journey.log_ids):
                raise ValueError("Choose a valid process candidate before adding attributes.")
            available = {item.suggestion_id: item for item in self.suggest_relationships(journey_id).suggestions}
            if not request.relationship_suggestion_ids or any(item not in available for item in request.relationship_suggestion_ids):
                raise ValueError("The selected process connection is no longer available.")
            candidate_journey = journey.model_copy(update={"log_ids": source_log_ids})
            raw_sources = self._source_files(candidate_journey)
            by_id = {log.log_id: (log, frame) for log, frame in raw_sources}
            relationships = [_revalidate_relationship(available[item], by_id) for item in request.relationship_suggestion_ids]
            if any(item is None for item in relationships):
                raise ValueError("The selected process connection is no longer available.")
            relationships = [item for item in relationships if item is not None]
            if not _all_files_connected(source_log_ids, relationships):
                raise ValueError("Connect every file in the selected process before adding attributes.")
            anchor = _recommended_anchor_log_id(candidate_journey, raw_sources, relationships)
            anchor_log_id = anchor
            sources = _propagate_case_ids(anchor, raw_sources, relationships)
        source_by_id = {log.log_id: (log, frame) for log, frame in sources}
        selected = source_by_id.get(request.source_log_id)
        if selected is None:
            raise ValueError("Choose an uploaded descriptive file from this journey.")
        log, lookup = selected
        if stored_journey.source_purposes.get(log.log_id) == "excluded":
            raise ValueError("An excluded file cannot add descriptive attributes.")
        if (
            len(set(request.attribute_columns)) != len(request.attribute_columns)
            or request.source_identifier_column in request.attribute_columns
            or request.source_identifier_column not in lookup.columns
            or any(column not in lookup.columns for column in request.attribute_columns)
        ):
            raise ValueError("Choose confirmed identifier and attribute columns.")
        labels = {column: request.output_labels.get(column, column).strip() for column in request.attribute_columns}
        protected = {"case_id", "activity", "timestamp", "source_file", "source_log_id", "source_row_number", "source_column"}
        existing_labels = {
            label.casefold()
            for item in stored_journey.attribute_mappings
            if item.source_log_id != log.log_id
            for label in item.output_labels.values()
        }
        label_keys = [value.casefold() for value in labels.values()]
        if (
            any(not value for value in labels.values())
            or len(set(label_keys)) != len(labels)
            or any(value in protected or value in existing_labels for value in label_keys)
        ):
            raise ValueError("Attribute output names must be unique and cannot overwrite process fields.")
        work = lookup.copy()
        work["__lookup_id__"] = work[request.source_identifier_column].map(_normalize)
        work = work[work["__lookup_id__"].ne("")]
        conflicts = work.groupby("__lookup_id__")[request.attribute_columns].nunique(dropna=False).gt(1).any(axis=1)
        if conflicts.any():
            raise ValueError("This file has conflicting values for one identifier; clean it or use it as process history.")
        work = work.drop_duplicates(subset=["__lookup_id__", *request.attribute_columns], keep="first")
        anchor_frame = next(frame for source, frame in sources if source.log_id == anchor_log_id)
        cases = {key for value in anchor_frame["__case_id__"] if (key := _normalize(value))}
        lookup_ids = set(work["__lookup_id__"])
        mapping = JourneyAttributeMapping(
            source_log_id=log.log_id,
            source_structure_fingerprint=_source_fingerprint(log),
            source_identifier_column=request.source_identifier_column,
            attribute_columns=request.attribute_columns, output_labels=labels,
            cardinality="many_process_to_one_attribute", matched_count=len(cases & lookup_ids),
            unmatched_count=len(cases - lookup_ids), coverage=round(len(cases & lookup_ids) / max(len(cases), 1), 4),
            source_rows={str(row["__lookup_id__"]): int(index) + log.source_row_offset for index, row in work.iterrows()},
        )
        mappings = [item for item in stored_journey.attribute_mappings if item.source_log_id != log.log_id] + [mapping]
        return self._save_update(
            stored_journey,
            stored_journey.model_copy(
                update={
                    "anchor_log_id": anchor_log_id,
                    "attribute_mappings": mappings,
                    "generated_log_id": None,
                    "first_finding": None,
                    "built_source_fingerprints": {},
                }
            ),
        )

    def _enrich_attributes(self, journey: JourneyRecord, events: pd.DataFrame, sources) -> list[dict]:
        by_id = {log.log_id: (log, frame) for log, frame in sources}
        provenance = []
        for mapping in journey.attribute_mappings:
            selected = by_id.get(mapping.source_log_id)
            if selected is None:
                raise ValueError("An attribute source is no longer available.")
            log, lookup = selected
            if (
                mapping.source_structure_fingerprint != _source_fingerprint(log)
                or mapping.source_identifier_column not in lookup.columns
                or any(column not in lookup.columns for column in mapping.attribute_columns)
            ):
                raise ValueError("An attribute source structure changed; confirm it again.")
            work = lookup.copy()
            work["__lookup_id__"] = work[mapping.source_identifier_column].map(_normalize)
            work = work[work["__lookup_id__"].ne("")]
            if work.groupby("__lookup_id__")[mapping.attribute_columns].nunique(dropna=False).gt(1).any(axis=1).any():
                raise ValueError("An attribute source now has conflicting values; it was not applied.")
            indexed = work.drop_duplicates(subset=["__lookup_id__", *mapping.attribute_columns], keep="first").set_index("__lookup_id__")
            for column in mapping.attribute_columns:
                label = mapping.output_labels[column]
                if label in events.columns:
                    raise ValueError("An attribute output name conflicts with the generated process fields.")
                events[label] = events["case_id"].map(_normalize).map(indexed[column])
            provenance.append({"source_log_id": log.log_id, "source_filename": log.original_filename, **mapping.model_dump(mode="json")})
        return provenance

    def build_selected_event_log(
        self,
        journey_id: str,
        request: JourneyBuildRequest,
    ) -> JourneyRecord:
        journey = self.get(journey_id)
        if journey is None:
            raise LookupError("Journey was not found.")
        source_log_ids = list(dict.fromkeys(request.source_log_ids))
        if len(source_log_ids) < 2 or not set(source_log_ids) <= set(journey.log_ids):
            raise ValueError("Choose a valid process candidate before building.")
        available = {
            item.suggestion_id: item
            for item in self.suggest_relationships(journey_id).suggestions
        }
        if not request.suggestion_ids or any(item not in available for item in request.suggestion_ids):
            raise ValueError("Relationship suggestion is no longer available.")
        selected_journey = journey.model_copy(update={"log_ids": source_log_ids})
        sources = self._source_files(selected_journey)
        source_by_id = {log.log_id: (log, frame) for log, frame in sources}
        relationships = [
            _revalidate_relationship(available[item], source_by_id)
            for item in dict.fromkeys(request.suggestion_ids)
        ]
        if any(item is None for item in relationships):
            raise ValueError("Relationship suggestion is no longer available.")
        relationships = [item for item in relationships if item is not None]
        if not _all_files_connected(source_log_ids, relationships):
            raise ValueError("Connect every file in the selected process before building.")
        steps = [step for step in request.steps if step.included]
        if len(steps) < 2 or any(
            step.source_log_id not in source_by_id
            or step.timestamp_column not in source_by_id[step.source_log_id][1].columns
            for step in steps
        ):
            raise ValueError("Confirm at least two valid process steps before building.")
        anchor_log_id = _recommended_anchor_log_id(selected_journey, sources, relationships)
        prepared = selected_journey.model_copy(update={
            "status": "steps_confirmed",
            "anchor_log_id": anchor_log_id,
            "confirmed_relationship": relationships[0],
            "confirmed_relationships": relationships,
            "confirmed_steps": request.steps,
            "generated_log_id": None,
            "first_finding": None,
        })
        self.store.set(journey_id, prepared.model_dump(mode="json"))
        return self.build_event_log(journey_id)

    def _source_files(self, journey: JourneyRecord):
        logs = [self.logs.get_log(log_id) for log_id in journey.log_ids]
        if any(log is None for log in logs):
            raise LookupError("A file used by this journey is no longer available.")
        return [
            (log, self.logs.read_frame(log))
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
            (log, self.logs.read_frame(log))
            for log in logs
            if log is not None
        ]
        return journey, relationships, _propagate_case_ids(
            journey.anchor_log_id
            or _recommended_anchor_log_id(journey, sources, relationships),
            sources,
            relationships,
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
    source_by_id = {log.log_id: (log, frame) for log, frame in sources}
    for step in steps:
        if not step.included or step.source_log_id not in source_by_id:
            continue
        log, frame = source_by_id[step.source_log_id]
        if step.timestamp_column not in frame.columns:
            continue
        matching = frame[frame["__case_id__"].map(lambda value: str(value) == case_id)]
        for row_index, row in matching.iterrows():
            timestamp = pd.to_datetime(row[step.timestamp_column], errors="coerce")
            if pd.isna(timestamp):
                continue
            events.append(
                JourneyStepEvent(
                    step_id=step.step_id,
                    activity_name=_row_activity_name(step, row),
                    timestamp=timestamp.isoformat(),
                    source_filename=step.source_filename,
                    source_row_number=int(row_index) + log.source_row_offset,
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
        activity_column = _suggest_activity_column(frame)
        case_sizes = frame["__case_id__"].value_counts() if "__case_id__" in frame else pd.Series(dtype=int)
        if case_sizes.empty or case_sizes.gt(1).mean() < 0.25:
            activity_column = None
        for column in _event_timestamp_columns(frame):
            steps.append(
                JourneyStep(
                    step_id=hashlib.sha256(f"{log.log_id}:{column}".encode()).hexdigest()[:12],
                    source_log_id=log.log_id,
                    source_filename=log.original_filename,
                    timestamp_column=column,
                    activity_name=(
                        _dynamic_activity_name(activity_column, column)
                        if activity_column
                        else _contextual_activity_name(log.original_filename, column)
                    ),
                    activity_column=activity_column,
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


def _event_sources(anchor_log_id, sources, relationships):
    anchor_relationships = [
        item
        for item in relationships
        if anchor_log_id in (item.left_log_id, item.right_log_id)
    ]
    if not anchor_relationships:
        return [item for item in sources if item[0].log_id == anchor_log_id]
    primary = max(anchor_relationships, key=lambda item: item.matched_distinct_count)
    anchor_column = (
        primary.left_column
        if primary.left_log_id == anchor_log_id
        else primary.right_column
    )
    case_subject = set(_name_words(anchor_column)) - set(_IDENTIFIER_HINTS)
    event_ids = {anchor_log_id}
    changed = True
    while changed:
        changed = False
        for item in relationships:
            left_subject = set(_name_words(item.left_column)) - set(_IDENTIFIER_HINTS)
            right_subject = set(_name_words(item.right_column)) - set(_IDENTIFIER_HINTS)
            if not case_subject.intersection(left_subject, right_subject):
                continue
            if item.left_log_id in event_ids or item.right_log_id in event_ids:
                before = len(event_ids)
                event_ids.update((item.left_log_id, item.right_log_id))
                changed = changed or len(event_ids) > before
    return [item for item in sources if item[0].log_id in event_ids]


def _event_timestamp_columns(frame: pd.DataFrame) -> list[str]:
    ignored = {"scheduled", "planned", "due", "modified"}
    return [
        column
        for column in _timestamp_columns(frame)
        if not ignored.intersection(_name_words(column))
    ]


def _suggest_activity_column(frame: pd.DataFrame) -> str | None:
    hints = {"activity", "operation", "stage", "step", "status", "task", "event"}
    candidates: list[tuple[int, int, str]] = []
    for column in frame.columns:
        words = set(_name_words(str(column)))
        series = frame[column].dropna()
        distinct = series.nunique()
        if not words.intersection(hints) or distinct < 2 or distinct > 100:
            continue
        candidates.append((len(words.intersection(hints)), -distinct, str(column)))
    return max(candidates, default=(0, 0, ""))[-1] or None


def _dynamic_activity_name(activity_column: str, timestamp_column: str) -> str:
    base_words = [
        word
        for word in _name_words(activity_column)
        if word not in {"sequence", "code", "id", "number", "no"}
    ]
    base = " ".join(base_words).title() or "Activity"
    timestamp_words = set(_name_words(timestamp_column))
    lifecycle = (
        "started"
        if "start" in timestamp_words
        else "completed"
        if timestamp_words.intersection({"end", "complete", "completed"})
        else _activity_name(timestamp_column)
    )
    return f"{base}: {lifecycle}"


def _row_activity_name(step: JourneyStep, row: pd.Series) -> str:
    if not step.activity_column or step.activity_column not in row:
        return step.activity_name
    value = row[step.activity_column]
    if pd.isna(value) or not str(value).strip():
        return step.activity_name
    base, separator, lifecycle = step.activity_name.partition(":")
    display = str(value).strip().removesuffix(".0")
    return f"{base} {display}{separator}{lifecycle}"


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


def _process_candidates(
    journey: JourneyRecord,
    sources,
    suggestions: list[RelationshipSuggestion],
) -> list[ProcessCandidate]:
    source_by_id = {log.log_id: (log, frame) for log, frame in sources}
    candidates: list[ProcessCandidate] = []
    for component in _relationship_components(journey.log_ids, suggestions):
        component_suggestions = [
            suggestion
            for suggestion in suggestions
            if suggestion.left_log_id in component
            and suggestion.right_log_id in component
        ]
        selected_ids = set(
            _recommended_relationships(component, component_suggestions)
        )
        relationships = [
            suggestion
            for suggestion in component_suggestions
            if suggestion.suggestion_id in selected_ids
        ]
        component_sources = [source_by_id[log_id] for log_id in component]
        connected = len(component) > 1 and len(relationships) == len(component) - 1
        if connected:
            anchor_log_id = _recommended_anchor_log_id(
                journey,
                component_sources,
                relationships,
            )
            mapped_sources = _propagate_case_ids(
                anchor_log_id,
                component_sources,
                relationships,
            )
        else:
            mapped_sources = []
            for log, frame in component_sources:
                prepared = frame.copy()
                prepared["__case_id__"] = pd.NA
                mapped_sources.append((log, prepared))

        event_sources = (
            _event_sources(anchor_log_id, mapped_sources, relationships)
            if connected
            else mapped_sources
        )
        event_sources = [
            item
            for item in event_sources
            if journey.source_purposes.get(item[0].log_id) != "descriptive_attributes"
        ]
        stages = _suggest_steps(event_sources)
        preview = _preview_steps(journey.journey_id, stages, mapped_sources)
        filenames = [log.original_filename for log, _ in component_sources]
        gaps: list[ProcessDataGap] = []
        if not connected:
            unnamed = any(_has_unconfirmed_columns(log) for log, _ in component_sources)
            gaps.append(
                ProcessDataGap(
                    code="missing_identifier",
                    message=(
                        "These files have no column labels. Add clear labels for "
                        "the shared business ID before Traceory connects them."
                        if unnamed
                        else
                        "Traceory could not find a shared identifier that safely "
                        "connects these files."
                    ),
                    source_filenames=filenames,
                )
            )
        if len(stages) < 2:
            gaps.append(
                ProcessDataGap(
                    code="missing_dates",
                    message=(
                        "Add at least two usable date columns to show how this "
                        "work changes over time."
                    ),
                    source_filenames=filenames,
                )
            )
        if connected and len(stages) >= 2 and len(preview.events) < 2:
            gaps.append(
                ProcessDataGap(
                    code="missing_history",
                    message=(
                        "The identifiers connect, but no dated history could be "
                        "matched for the same business item."
                    ),
                    source_filenames=filenames,
                )
            )

        date_score = 40 if len(stages) >= 2 else 20 if stages else 0
        completeness_score = (
            (40 if connected else 0)
            + date_score
            + (20 if len(preview.events) >= 2 else 0)
        )
        title = (
            f"{_file_summary(*source_by_id[anchor_log_id]).likely_role} process"
            if connected and any(step.activity_column for step in stages)
            else f"{stages[0].activity_name} to {stages[-1].activity_name}"
            if len(stages) >= 2
            else (
                f"{stages[0].activity_name} process"
                if stages
                else f"{_file_summary(*component_sources[0]).likely_role} process"
            )
        )
        candidates.append(
            ProcessCandidate(
                candidate_id=hashlib.sha256(
                    ":".join(sorted(component)).encode()
                ).hexdigest()[:12],
                title=title,
                summary=(
                    f"{len(component)} files support {len(stages)} dated steps "
                    f"linked by {len(relationships)} identifier connections."
                    if not gaps
                    else (
                        f"{len(component)} file(s) contain partial process evidence, "
                        "but more data is needed before Traceory can build it safely."
                    )
                ),
                source_log_ids=component,
                source_filenames=filenames,
                relationships=relationships,
                stages=stages,
                completeness_score=completeness_score,
                status="ready" if not gaps else "needs_data",
                gaps=gaps,
            )
        )
    return sorted(
        candidates,
        key=lambda item: (
            item.status != "ready",
            -item.completeness_score,
            -len(item.source_log_ids),
            item.title.casefold(),
        ),
    )[:5]


def _relationship_components(
    log_ids: list[str],
    suggestions: list[RelationshipSuggestion],
) -> list[list[str]]:
    adjacent = {log_id: set() for log_id in log_ids}
    for suggestion in suggestions:
        adjacent[suggestion.left_log_id].add(suggestion.right_log_id)
        adjacent[suggestion.right_log_id].add(suggestion.left_log_id)

    components: list[list[str]] = []
    seen: set[str] = set()
    for log_id in log_ids:
        if log_id in seen:
            continue
        pending = [log_id]
        component: set[str] = set()
        while pending:
            current = pending.pop()
            if current in component:
                continue
            component.add(current)
            pending.extend(adjacent[current] - component)
        seen.update(component)
        components.append([item for item in log_ids if item in component])
    return components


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


def _revalidate_relationship(
    suggestion: RelationshipSuggestion,
    source_by_id: dict,
) -> RelationshipSuggestion | None:
    left_source = source_by_id.get(suggestion.left_log_id)
    right_source = source_by_id.get(suggestion.right_log_id)
    if left_source is None or right_source is None:
        return None
    left_log, left = left_source
    right_log, right = right_source
    if suggestion.left_column not in left.columns or suggestion.right_column not in right.columns:
        return None
    left_values = _value_index(left[suggestion.left_column])
    right_values = _value_index(right[suggestion.right_column])
    shared = set(left_values) & set(right_values)
    left_rate = len(shared) / max(len(left_values), 1)
    right_rate = len(shared) / max(len(right_values), 1)
    cardinality = _cardinality(left_values, right_values, shared)
    if len(shared) < 2 or max(left_rate, right_rate) < 0.2 or cardinality == "many_to_many":
        return None
    return RelationshipSuggestion(
        suggestion_id=suggestion.suggestion_id,
        left_log_id=left_log.log_id,
        right_log_id=right_log.log_id,
        left_filename=left_log.original_filename,
        right_filename=right_log.original_filename,
        left_column=suggestion.left_column,
        right_column=suggestion.right_column,
        left_row_count=len(left),
        right_row_count=len(right),
        matched_distinct_count=len(shared),
        left_match_rate=round(left_rate, 4),
        right_match_rate=round(right_rate, 4),
        unmatched_left_distinct_count=len(left_values) - len(shared),
        unmatched_right_distinct_count=len(right_values) - len(shared),
        duplicate_left_rows=sum(max(0, len(rows) - 1) for rows in left_values.values()),
        duplicate_right_rows=sum(max(0, len(rows) - 1) for rows in right_values.values()),
        cardinality=cardinality,
        sample_matches=[left_values[key][0] for key in sorted(shared)[:5]],
        unmatched_left_examples=[left_values[key][0] for key in sorted(set(left_values) - shared)[:5]],
        unmatched_right_examples=[right_values[key][0] for key in sorted(set(right_values) - shared)[:5]],
        rationale=[
            f"{len(shared)} distinct values appear in both columns.",
            f"{left_rate:.1%} of {left_log.original_filename} identifiers have a match.",
            _cardinality_explanation(cardinality),
        ],
    )


def _generated_process_summary(
    events: pd.DataFrame,
    sources,
    relationships: list[RelationshipSuggestion],
    steps: list[JourneyStep],
    attribute_mappings: list[JourneyAttributeMapping] | None = None,
) -> str:
    item_count = events["case_id"].nunique()
    step_count = sum(step.included for step in steps)
    summary = (
        f"{item_count:,} items moved through {step_count} confirmed steps across "
        f"{len(sources)} files"
    )
    timestamps = pd.to_datetime(events["timestamp"], errors="coerce").dropna()
    if not timestamps.empty:
        start, end = timestamps.min(), timestamps.max()
        summary += f" between {_plain_date(start)} and {_plain_date(end)}"
    summary += "."
    if not relationships:
        return summary
    summary += f" {len(relationships)} confirmed connection(s) were used."
    limitation = min(
        relationships,
        key=lambda item: min(item.left_match_rate, item.right_match_rate),
    )
    coverage = min(limitation.left_match_rate, limitation.right_match_rate)
    unmatched = (
        limitation.unmatched_left_distinct_count
        + limitation.unmatched_right_distinct_count
    )
    if coverage < 1 or unmatched:
        summary += (
            f" The lowest match coverage was {coverage:.0%}, leaving "
            f"{unmatched:,} source identifiers unmatched."
        )
    for mapping in attribute_mappings or []:
        labels = ", ".join(mapping.output_labels.values())
        summary += (
            f" {labels} {'were' if len(mapping.output_labels) > 1 else 'was'} available for "
            f"{mapping.coverage:.0%} of items; {mapping.unmatched_count:,} had no matching reference record."
        )
    return summary


def _plain_date(value: pd.Timestamp) -> str:
    return f"{value.day} {value.strftime('%B %Y')}"


def _file_summary(log, frame: pd.DataFrame) -> JourneyFileSummary:
    stem = Path(log.original_filename).stem
    words = [
        word
        for word in _name_words(stem)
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
    if not log_ids:
        return []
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


def _recommended_anchor_log_id(journey, sources, relationships) -> str:
    if journey.anchor_log_id in {log.log_id for log, _ in sources}:
        return journey.anchor_log_id

    frames = {log.log_id: frame for log, frame in sources}
    filenames = {log.log_id: log.original_filename for log, _ in sources}
    source_order = {log_id: index for index, log_id in enumerate(journey.log_ids)}
    case_words = {
        word
        for word in journey.case_label.casefold().replace("_", " ").replace("-", " ").split()
        if len(word) > 1
    }
    candidates: list[tuple[tuple, str]] = []
    for relationship in relationships:
        for log_id, column in (
            (relationship.left_log_id, relationship.left_column),
            (relationship.right_log_id, relationship.right_column),
        ):
            frame = frames[log_id]
            values = frame[column].dropna().astype(str).str.strip().replace("", pd.NA).dropna()
            text = f"{filenames[log_id]} {column}".casefold().replace("_", " ").replace("-", " ")
            candidates.append(
                (
                    (
                        sum(word in text.split() for word in case_words),
                        _identifier_name_score(column),
                        values.nunique() / max(len(values), 1),
                        values.nunique(),
                        -source_order[log_id],
                    ),
                    log_id,
                )
            )
    return max(candidates)[1] if candidates else journey.log_ids[0]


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
    include_many_to_many: bool = False,
):
    candidates: list[
        tuple[tuple[int, float, int, str, str], RelationshipSuggestion]
    ] = []
    for left_column in _identifier_columns(left):
        left_values = _value_index(left[left_column])
        for right_column in _identifier_columns(right):
            if not _identifier_names_match(left_column, right_column):
                continue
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
            if cardinality == "many_to_many" and not include_many_to_many:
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
    ranked = [
        item for _, item in sorted(candidates, key=lambda pair: pair[0], reverse=True)
    ]
    safe = [item for item in ranked if item.cardinality != "many_to_many"][:limit]
    unsafe = [item for item in ranked if item.cardinality == "many_to_many"][:limit]
    return safe + unsafe if include_many_to_many else safe


def _identifier_columns(frame: pd.DataFrame) -> list[str]:
    columns: list[str] = []
    for column in frame.columns:
        series = frame[column].dropna()
        name = str(column)
        generated_name = re.fullmatch(r"column\s+\d+", name.casefold().strip())
        if (
            series.empty
            or generated_name
            or _is_non_identifier_column(name)
            or pd.api.types.is_datetime64_any_dtype(series)
            or (
                pd.api.types.is_numeric_dtype(series)
                and _identifier_name_score(name) == 0
            )
        ):
            continue
        distinct = series.astype(str).str.strip().replace("", pd.NA).dropna().nunique()
        if distinct >= 2 and (
            _identifier_name_score(name) > 0 or distinct / len(series) >= 0.5
        ):
            columns.append(name)
    return columns


def _identifier_name_score(column: str) -> int:
    return sum(hint in _name_words(column) for hint in _IDENTIFIER_HINTS)


def _is_non_identifier_column(column: str) -> bool:
    return any(hint in _name_words(column) for hint in _NON_IDENTIFIER_HINTS)


def _name_words(value: str) -> list[str]:
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", value)
    return spaced.casefold().replace("_", " ").replace("-", " ").split()


def _identifier_names_match(left: str, right: str) -> bool:
    left_words = _name_words(left)
    right_words = _name_words(right)
    if left_words == right_words:
        return True
    generic = set(_IDENTIFIER_HINTS)
    return bool((set(left_words) - generic) & (set(right_words) - generic))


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
    if isinstance(value, Real) and not isinstance(value, bool) and float(value).is_integer():
        return str(int(value))
    return str(value).strip().casefold()


def _source_fingerprint(log) -> str:
    return log.structure_fingerprint or log.content_hash or log.log_id


def _has_unconfirmed_columns(log) -> bool:
    return log.header_detected is False and log.confirmed_header_mode is None


def _timestamp_columns(frame: pd.DataFrame) -> list[str]:
    columns: list[str] = []
    for column in frame.columns:
        series = frame[column].dropna()
        if series.empty:
            continue
        column_name = str(column).casefold().replace("_", " ").replace("-", " ")
        if not (
            pd.api.types.is_datetime64_any_dtype(series)
            or any(word in column_name for word in ("date", "time", " at"))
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
