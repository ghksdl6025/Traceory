from fastapi import APIRouter, HTTPException

from process_app.api.errors import error_detail
from process_app.schemas.api_process_story import ProcessStory
from process_app.schemas.api_journeys import (
    JourneyCreateRequest,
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
from process_app.services.process_story_service import ProcessStoryError, ProcessStoryService


router = APIRouter()


@router.post("", response_model=JourneyRecord)
def create_journey(request: JourneyCreateRequest) -> JourneyRecord:
    try:
        return JourneyService().create(request)
    except LookupError as error:
        raise HTTPException(404, error_detail("log_not_found", str(error))) from error
    except ValueError as error:
        raise HTTPException(400, error_detail("invalid_journey", str(error))) from error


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
def get_process_story(journey_id: str) -> ProcessStory:
    try:
        return ProcessStoryService().get(journey_id)
    except ProcessStoryError as error:
        raise HTTPException(
            error.status_code,
            error_detail(error.error_code, str(error)),
        ) from error
