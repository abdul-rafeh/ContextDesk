from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import ConflictError, InvalidRequestError, ResourceNotFoundError
from app.models.conversation import Conversation, ConversationStatus
from app.repositories.conversations import ConversationListRecord, ConversationRepository

DEFAULT_CONVERSATION_TITLE = "New conversation"


@dataclass(frozen=True)
class ConversationPageResult:
    items: list[ConversationListRecord]
    limit: int
    offset: int


class ConversationService:
    def __init__(
        self,
        session: AsyncSession,
        repository: ConversationRepository | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.session = session
        self.repository = repository or ConversationRepository(session)
        self.settings = settings or get_settings()

    async def create_conversation(
        self,
        *,
        organization_id: UUID,
        created_by_user_id: UUID,
        title: str | None = None,
    ) -> Conversation:
        prepared_title = self.validate_title(title) if title else DEFAULT_CONVERSATION_TITLE
        conversation = Conversation(
            organization_id=organization_id,
            created_by_user_id=created_by_user_id,
            title=prepared_title,
            status=ConversationStatus.ACTIVE,
        )
        try:
            conversation = await self.repository.create(conversation)
            await self.session.commit()
            return conversation
        except Exception:
            await self.session.rollback()
            raise

    async def list_conversations(
        self,
        *,
        organization_id: UUID,
        status: ConversationStatus | None,
        limit: int | None,
        offset: int,
    ) -> ConversationPageResult:
        page_size = self.clamp_limit(limit)
        items = await self.repository.list_for_organization(
            organization_id=organization_id,
            status=status,
            limit=page_size,
            offset=offset,
        )
        return ConversationPageResult(items=items, limit=page_size, offset=offset)

    async def get_conversation(
        self, *, organization_id: UUID, conversation_id: UUID
    ) -> Conversation:
        conversation = await self.repository.get_by_id_for_organization(
            organization_id=organization_id,
            conversation_id=conversation_id,
        )
        if conversation is None:
            raise ResourceNotFoundError("Conversation", str(conversation_id))
        return conversation

    async def update_title(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        title: str,
    ) -> Conversation:
        conversation = await self.get_conversation(
            organization_id=organization_id,
            conversation_id=conversation_id,
        )
        prepared = self.validate_title(title)
        try:
            conversation = await self.repository.update_title(conversation, prepared)
            await self.session.commit()
            return conversation
        except Exception:
            await self.session.rollback()
            raise

    async def archive_conversation(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
    ) -> Conversation:
        conversation = await self.get_conversation(
            organization_id=organization_id,
            conversation_id=conversation_id,
        )
        if conversation.status == ConversationStatus.ARCHIVED:
            return conversation
        try:
            conversation = await self.repository.archive(conversation)
            await self.session.commit()
            return conversation
        except Exception:
            await self.session.rollback()
            raise

    def clamp_limit(self, limit: int | None) -> int:
        if limit is None:
            return self.settings.chat_default_page_size
        if limit <= 0:
            raise InvalidRequestError("Limit must be greater than 0")
        return min(limit, self.settings.chat_max_page_size)

    def validate_title(self, title: str) -> str:
        prepared = deterministic_title(title, self.settings.chat_max_title_characters)
        if not prepared:
            raise InvalidRequestError("Conversation title cannot be empty")
        return prepared


def deterministic_title(content: str, max_characters: int) -> str:
    without_controls = re.sub(r"[\x00-\x1f\x7f]", " ", content)
    collapsed = " ".join(without_controls.strip().split())
    if len(collapsed) <= max_characters:
        return collapsed
    if max_characters <= 3:
        return collapsed[:max_characters]
    return f"{collapsed[: max_characters - 3].rstrip()}..."


def assert_active_conversation(conversation: Conversation) -> None:
    if conversation.status != ConversationStatus.ACTIVE:
        raise ConflictError("Conversation is archived")


def utc_now() -> datetime:
    return datetime.now(UTC)
