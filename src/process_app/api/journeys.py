from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException

from process_app.api.errors import error_detail
from process_app.schemas.api_process_story import ProcessStory
from process_app.schemas.api_journeys import (
    JourneyCreateRequest,
    FindingReviewBaseline,
    FindingReviewRecord,
    FindingReviewRequest,
    FindingRemeasureRequest,
    FindingRemeasureResponse,
    JourneyBuildRequest,
    JourneyAttributeMappingRequest,
    JourneySourcePurposeRequest,
    JourneyRecipe,
    JourneyRecipeCompatibility,
    JourneyRecord,
    KnowledgeGraphResponse,
    ProcessAssistanceRequest,
    ProcessAssistanceResponse,
    ProcessDraftResponse,
    RelationshipConfirmRequest,
    RelationshipSuggestionsResponse,
    JourneyStepPreviewRequest,
    JourneyStepPreviewResponse,
)
from process_app.services.journey_service import JourneyService
from process_app.services.process_assistance_service import ProcessAssistanceService
from process_app.services.process_story_service import (
    ProcessStoryError,
    ProcessStoryService,
    compare_finding_review,
)


router = APIRouter()


@router.post("", response_model=JourneyRecord)
def create_journey(request: JourneyCreateRequest) -> JourneyRecord:
    try:
        return JourneyService().create(request)
    except LookupError as error:
        raise HTTPException(404, error_detail("log_not_found", str(error))) from error
    except ValueError as error:
        raise HTTPException(400, error_detail("invalid_journey", str(error))) from error


@router.get("/by-generated-log/{generated_log_id}", response_model=JourneyRecord)
def get_journey_by_generated_log(generated_log_id: str) -> JourneyRecord:
    journey = JourneyService().get_by_generated_log(generated_log_id)
    if journey is None:
        raise HTTPException(404, error_detail("journey_not_found", "Journey was not found."))
    return journey


@router.get("/{journey_id}", response_model=JourneyRecord)
def get_journey(journey_id: str) -> JourneyRecord:
    journey = JourneyService().get(journey_id)
    if journey is None:
        raise HTTPException(404, error_detail("journey_not_found", "Journey was not found."))
    return journey


@router.get(
    "/{journey_id}/recipe-options",
    response_model=list[JourneyRecipeCompatibility],
)
def recipe_options(journey_id: str) -> list[JourneyRecipeCompatibility]:
    try:
        return JourneyService().recipe_options(journey_id)
    except LookupError as error:
        raise HTTPException(404, error_detail("journey_not_found", str(error))) from error


@router.post("/{journey_id}/recipe", response_model=JourneyRecipe)
def save_recipe(journey_id: str) -> JourneyRecipe:
    try:
        return JourneyService().save_recipe(journey_id)
    except LookupError as error:
        raise HTTPException(404, error_detail("journey_not_found", str(error))) from error
    except ValueError as error:
        raise HTTPException(400, error_detail("journey_not_ready", str(error))) from error


@router.post("/{journey_id}/recipes/{recipe_id}/apply", response_model=JourneyRecord)
def apply_recipe(journey_id: str, recipe_id: str) -> JourneyRecord:
    try:
        return JourneyService().apply_recipe(journey_id, recipe_id)
    except LookupError as error:
        raise HTTPException(404, error_detail("recipe_not_found", str(error))) from error
    except ValueError as error:
        raise HTTPException(400, error_detail("recipe_incompatible", str(error))) from error


@router.post("/{journey_id}/undo", response_model=JourneyRecord)
def undo_journey(journey_id: str) -> JourneyRecord:
    try:
        return JourneyService().undo(journey_id)
    except LookupError as error:
        raise HTTPException(404, error_detail("journey_not_found", str(error))) from error
    except ValueError as error:
        raise HTTPException(400, error_detail("nothing_to_undo", str(error))) from error


@router.get("/{journey_id}/relationship-suggestions", response_model=RelationshipSuggestionsResponse)
def relationship_suggestions(journey_id: str) -> RelationshipSuggestionsResponse:
    try:
        return JourneyService().suggest_relationships(journey_id)
    except LookupError as error:
        raise HTTPException(404, error_detail("journey_not_found", str(error))) from error
    except (OSError, ValueError) as error:
        raise HTTPException(400, error_detail("relationship_analysis_failed", str(error))) from error


@router.get("/{journey_id}/process-draft", response_model=ProcessDraftResponse)
def process_draft(journey_id: str) -> ProcessDraftResponse:
    try:
        return JourneyService().process_draft(journey_id)
    except LookupError as error:
        raise HTTPException(404, error_detail("journey_not_found", str(error))) from error
    except (OSError, ValueError) as error:
        raise HTTPException(400, error_detail("process_draft_failed", str(error))) from error


@router.get("/{journey_id}/knowledge-graph", response_model=KnowledgeGraphResponse)
def knowledge_graph(journey_id: str) -> KnowledgeGraphResponse:
    try:
        return JourneyService().knowledge_graph(journey_id)
    except LookupError as error:
        raise HTTPException(404, error_detail("journey_not_found", str(error))) from error
    except (OSError, ValueError) as error:
        raise HTTPException(400, error_detail("knowledge_graph_failed", str(error))) from error


@router.post("/{journey_id}/process-assistance", response_model=ProcessAssistanceResponse)
def process_assistance(
    journey_id: str,
    request: ProcessAssistanceRequest,
) -> ProcessAssistanceResponse:
    try:
        return ProcessAssistanceService().assist(journey_id, request)
    except LookupError as error:
        raise HTTPException(404, error_detail("journey_not_found", str(error))) from error
    except (OSError, ValueError) as error:
        raise HTTPException(400, error_detail("process_assistance_failed", str(error))) from error


@router.post("/{journey_id}/relationship", response_model=JourneyRecord)
def confirm_relationship(journey_id: str, request: RelationshipConfirmRequest) -> JourneyRecord:
    try:
        suggestion_ids = request.suggestion_ids or (
            [request.suggestion_id] if request.suggestion_id else []
        )
        return JourneyService().confirm(
            journey_id,
            suggestion_ids,
            rejected_suggestion_ids=request.rejected_suggestion_ids,
            anchor_log_id=request.anchor_log_id,
        )
    except LookupError as error:
        raise HTTPException(404, error_detail("journey_not_found", str(error))) from error
    except ValueError as error:
        raise HTTPException(400, error_detail("invalid_relationship", str(error))) from error


@router.get("/{journey_id}/step-suggestions", response_model=JourneyStepPreviewResponse)
def step_suggestions(journey_id: str) -> JourneyStepPreviewResponse:
    try:
        return JourneyService().suggest_steps(journey_id)
    except LookupError as error:
        raise HTTPException(404, error_detail("journey_not_found", str(error))) from error
    except ValueError as error:
        raise HTTPException(400, error_detail("relationship_required", str(error))) from error


@router.post("/{journey_id}/step-preview", response_model=JourneyStepPreviewResponse)
def preview_steps(
    journey_id: str,
    request: JourneyStepPreviewRequest,
) -> JourneyStepPreviewResponse:
    try:
        return JourneyService().preview_steps(journey_id, request.steps)
    except LookupError as error:
        raise HTTPException(404, error_detail("journey_not_found", str(error))) from error
    except ValueError as error:
        raise HTTPException(400, error_detail("invalid_steps", str(error))) from error


@router.post("/{journey_id}/steps", response_model=JourneyRecord)
def confirm_steps(
    journey_id: str,
    request: JourneyStepPreviewRequest,
) -> JourneyRecord:
    try:
        return JourneyService().confirm_steps(journey_id, request.steps)
    except LookupError as error:
        raise HTTPException(404, error_detail("journey_not_found", str(error))) from error
    except ValueError as error:
        raise HTTPException(400, error_detail("invalid_steps", str(error))) from error


@router.post("/{journey_id}/investigation-reviewed", response_model=JourneyRecord)
def mark_investigation_reviewed(journey_id: str) -> JourneyRecord:
    try:
        return JourneyService().mark_investigation_reviewed(journey_id)
    except LookupError as error:
        raise HTTPException(404, error_detail("journey_not_found", str(error))) from error
    except ValueError as error:
        raise HTTPException(400, error_detail("relationship_required", str(error))) from error


@router.put("/{journey_id}/finding-reviews/{finding_id}", response_model=JourneyRecord)
def save_finding_review(
    journey_id: str,
    finding_id: str,
    request: FindingReviewRequest,
) -> JourneyRecord:
    service = JourneyService()
    journey = service.get(journey_id)
    if journey is None:
        raise HTTPException(404, error_detail("journey_not_found", "Journey was not found."))
    try:
        story = ProcessStoryService(journey_service=service).get(
            journey_id,
            include_ai_priority=True,
        )
    except ProcessStoryError as error:
        raise HTTPException(error.status_code, error_detail(error.error_code, str(error))) from error
    finding = next((item for item in story.findings if item.finding_id == finding_id), None)
    if finding is None:
        raise HTTPException(404, error_detail("finding_not_found", "This finding is no longer available."))
    previous = journey.finding_reviews.get(finding_id)
    now = datetime.now(UTC)
    record = FindingReviewRecord(
        **request.model_dump(),
        finding_id=finding_id,
        finding_algorithm_version=story.provenance.finding_algorithm_version,
        priority_source=(
            request.priority_source_hint
            if request.priority_source_hint == "ai" or story.priority_finding_id == finding_id
            else "not_priority"
        ),
        baseline=FindingReviewBaseline(
            source_log_ids=story.scope.source_log_ids,
            start_at=story.scope.start_at,
            end_at=story.scope.end_at,
            case_count=story.scope.case_count,
            event_count=story.scope.event_count,
            metric_reference=f"{finding.finding_type}:{':'.join(finding.stage_ids)}",
            stage_ids=finding.stage_ids,
            evidence_ids=[item.evidence_id for item in finding.evidence_refs],
        ),
        created_at=previous.created_at if previous else now,
        updated_at=now,
    )
    return service.save_finding_review(journey_id, record)


@router.delete("/{journey_id}/finding-reviews/{finding_id}", response_model=JourneyRecord)
def clear_finding_review(journey_id: str, finding_id: str) -> JourneyRecord:
    try:
        return JourneyService().clear_finding_review(journey_id, finding_id)
    except LookupError as error:
        raise HTTPException(404, error_detail("journey_not_found", str(error))) from error


@router.post(
    "/{journey_id}/finding-reviews/{finding_id}/remeasure",
    response_model=FindingRemeasureResponse,
)
def remeasure_finding(
    journey_id: str,
    finding_id: str,
    request: FindingRemeasureRequest,
) -> FindingRemeasureResponse:
    journeys = JourneyService()
    journey = journeys.get(journey_id)
    if journey is None:
        raise HTTPException(404, error_detail("journey_not_found", "Journey was not found."))
    review = journey.finding_reviews.get(finding_id)
    if review is None:
        raise HTTPException(404, error_detail("review_not_found", "Save this finding for review first."))
    stories = ProcessStoryService(journey_service=journeys)
    try:
        baseline_story = stories.get(journey_id)
        followup_journey = journeys.get_by_generated_log(request.followup_log_id)
        followup_story = (
            stories.get(followup_journey.journey_id)
            if followup_journey
            else stories.get_for_log(request.followup_log_id)
        )
    except ProcessStoryError as error:
        raise HTTPException(error.status_code, error_detail(error.error_code, str(error))) from error
    return compare_finding_review(review, baseline_story, followup_story)


@router.post("/{journey_id}/build", response_model=JourneyRecord)
def build_journey_event_log(
    journey_id: str,
    request: JourneyBuildRequest | None = None,
) -> JourneyRecord:
    try:
        if request and request.source_log_ids:
            return JourneyService().build_selected_event_log(journey_id, request)
        return JourneyService().build_event_log(journey_id)
    except LookupError as error:
        raise HTTPException(404, error_detail("journey_not_found", str(error))) from error
    except ValueError as error:
        raise HTTPException(400, error_detail("journey_not_ready", str(error))) from error


@router.post("/{journey_id}/sources/{log_id}/purpose", response_model=JourneyRecord)
def set_source_purpose(journey_id: str, log_id: str, request: JourneySourcePurposeRequest) -> JourneyRecord:
    try:
        return JourneyService().set_source_purpose(journey_id, log_id, request.purpose)
    except LookupError as error:
        raise HTTPException(404, error_detail("journey_not_found", str(error))) from error
    except ValueError as error:
        raise HTTPException(400, error_detail("invalid_source_purpose", str(error))) from error


@router.post("/{journey_id}/attribute-mapping", response_model=JourneyRecord)
def validate_attribute_mapping(journey_id: str, request: JourneyAttributeMappingRequest) -> JourneyRecord:
    try:
        return JourneyService().validate_attribute_mapping(journey_id, request)
    except LookupError as error:
        raise HTTPException(404, error_detail("journey_not_found", str(error))) from error
    except ValueError as error:
        raise HTTPException(400, error_detail("invalid_attribute_mapping", str(error))) from error


@router.get("/{journey_id}/process-story", response_model=ProcessStory)
def get_process_story(
    journey_id: str,
    ai_priority: bool = False,
    language: str = "English",
) -> ProcessStory:
    try:
        return ProcessStoryService().get(
            journey_id,
            include_ai_priority=ai_priority,
            language=language,
        )
    except ProcessStoryError as error:
        raise HTTPException(
            error.status_code,
            error_detail(error.error_code, str(error)),
        ) from error
