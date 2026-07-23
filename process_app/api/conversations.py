from fastapi import APIRouter, HTTPException

from process_app.api.errors import error_detail
from process_app.schemas.api_conversations import ConversationResponse
from process_app.services.conversation_service import ConversationService


router = APIRouter()


@router.get("/{conversation_id}", response_model=ConversationResponse)
def get_conversation(conversation_id: str) -> ConversationResponse:
    conversation = ConversationService().get_conversation(conversation_id)
    if conversation is None:
        raise HTTPException(
            status_code=404,
            detail=error_detail("conversation_not_found", "Conversation not found"),
        )
    return conversation
