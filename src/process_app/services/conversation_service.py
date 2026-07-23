import json
from datetime import UTC, datetime
from uuid import uuid4

from process_app.config import settings
from process_app.schemas.api_conversations import ConversationMessage, ConversationResponse


class ConversationService:
    def create_conversation(self) -> str:
        settings.conversations_dir.mkdir(parents=True, exist_ok=True)
        conversation_id = uuid4().hex
        self._path(conversation_id).touch()
        return conversation_id

    def get_conversation(self, conversation_id: str) -> ConversationResponse | None:
        path = self._path(conversation_id)
        if not path.exists():
            return None
        return ConversationResponse(
            conversation_id=conversation_id,
            messages=[
                ConversationMessage.model_validate(json.loads(line))
                for line in path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ],
        )

    def append(
        self,
        conversation_id: str,
        *,
        role: str,
        text: str,
        run_id: str | None = None,
        status: str | None = None,
    ) -> None:
        path = self._path(conversation_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        message = ConversationMessage(
            role=role,
            text=text,
            run_id=run_id,
            status=status,
            created_at=datetime.now(UTC).isoformat(),
        )
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(message.model_dump(mode="json"), ensure_ascii=False) + "\n")

    def recent(self, conversation_id: str, limit: int = 8) -> list[ConversationMessage]:
        conversation = self.get_conversation(conversation_id)
        if conversation is None:
            return []
        return conversation.messages[-limit:]

    def _path(self, conversation_id: str):
        return settings.conversations_dir / f"{conversation_id}.jsonl"
