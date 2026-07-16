from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.conversation import (
    Conversation,
    ConversationMessage,
    ConversationMessageRole,
    ConversationMessageStatus,
    ConversationStatus,
    MessageCitation,
)


@dataclass(frozen=True)
class ConversationListRecord:
    conversation: Conversation
    message_count: int


class ConversationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, conversation: Conversation) -> Conversation:
        self.session.add(conversation)
        await self.session.flush()
        await self.session.refresh(conversation)
        return conversation

    async def get_by_id_for_organization(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        for_update: bool = False,
    ) -> Conversation | None:
        statement = select(Conversation).where(
            Conversation.organization_id == organization_id,
            Conversation.id == conversation_id,
        )
        if for_update:
            statement = statement.with_for_update()
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_for_organization(
        self,
        *,
        organization_id: UUID,
        status: ConversationStatus | None,
        limit: int,
        offset: int,
    ) -> list[ConversationListRecord]:
        message_count = func.count(ConversationMessage.id).label("message_count")
        statement = (
            select(Conversation, message_count)
            .outerjoin(ConversationMessage, ConversationMessage.conversation_id == Conversation.id)
            .where(Conversation.organization_id == organization_id)
            .group_by(Conversation.id)
            .order_by(
                Conversation.last_message_at.desc().nulls_last(),
                Conversation.updated_at.desc(),
                Conversation.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        )
        if status is not None:
            statement = statement.where(Conversation.status == status)
        rows = (await self.session.execute(statement)).all()
        return [
            ConversationListRecord(conversation=row[0], message_count=int(row[1])) for row in rows
        ]

    async def update_title(self, conversation: Conversation, title: str) -> Conversation:
        conversation.title = title
        await self.session.flush()
        await self.session.refresh(conversation)
        return conversation

    async def archive(self, conversation: Conversation) -> Conversation:
        conversation.status = ConversationStatus.ARCHIVED
        await self.session.flush()
        await self.session.refresh(conversation)
        return conversation

    async def touch_last_message_at(
        self, conversation_id: UUID, when: datetime | None = None
    ) -> None:
        await self.session.execute(
            update(Conversation)
            .where(Conversation.id == conversation_id)
            .values(last_message_at=when or datetime.now(UTC), updated_at=when or datetime.now(UTC))
        )
        await self.session.flush()


class ConversationMessageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, message: ConversationMessage) -> ConversationMessage:
        self.session.add(message)
        await self.session.flush()
        await self.session.refresh(message)
        return message

    async def get_by_id_for_organization(
        self,
        *,
        organization_id: UUID,
        message_id: UUID,
        for_update: bool = False,
        with_citations: bool = False,
    ) -> ConversationMessage | None:
        statement = select(ConversationMessage).where(
            ConversationMessage.organization_id == organization_id,
            ConversationMessage.id == message_id,
        )
        if with_citations:
            statement = statement.options(selectinload(ConversationMessage.citations))
        if for_update:
            statement = statement.with_for_update()
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_client_message_id(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        client_message_id: str,
    ) -> ConversationMessage | None:
        result = await self.session.execute(
            select(ConversationMessage).where(
                ConversationMessage.organization_id == organization_id,
                ConversationMessage.conversation_id == conversation_id,
                ConversationMessage.client_message_id == client_message_id,
                ConversationMessage.role == ConversationMessageRole.USER,
            )
        )
        return result.scalar_one_or_none()

    async def get_assistant_reply(
        self,
        *,
        organization_id: UUID,
        user_message_id: UUID,
        with_citations: bool = False,
    ) -> ConversationMessage | None:
        statement = select(ConversationMessage).where(
            ConversationMessage.organization_id == organization_id,
            ConversationMessage.in_reply_to_message_id == user_message_id,
            ConversationMessage.role == ConversationMessageRole.ASSISTANT,
        )
        if with_citations:
            statement = statement.options(selectinload(ConversationMessage.citations))
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def has_pending_assistant(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
    ) -> bool:
        result = await self.session.execute(
            select(ConversationMessage.id)
            .where(
                ConversationMessage.organization_id == organization_id,
                ConversationMessage.conversation_id == conversation_id,
                ConversationMessage.role == ConversationMessageRole.ASSISTANT,
                ConversationMessage.status == ConversationMessageStatus.PENDING,
            )
            .limit(1)
        )
        return result.scalar_one_or_none() is not None

    async def list_for_conversation(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        limit: int,
        offset: int,
    ) -> Sequence[ConversationMessage]:
        result = await self.session.execute(
            select(ConversationMessage)
            .options(selectinload(ConversationMessage.citations))
            .where(
                ConversationMessage.organization_id == organization_id,
                ConversationMessage.conversation_id == conversation_id,
            )
            .order_by(ConversationMessage.created_at.asc(), ConversationMessage.id.asc())
            .limit(limit)
            .offset(offset)
        )
        return result.scalars().all()

    async def list_recent_completed_for_history(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        limit: int,
    ) -> list[ConversationMessage]:
        result = await self.session.execute(
            select(ConversationMessage)
            .where(
                ConversationMessage.organization_id == organization_id,
                ConversationMessage.conversation_id == conversation_id,
                ConversationMessage.status == ConversationMessageStatus.COMPLETED,
            )
            .order_by(ConversationMessage.created_at.desc(), ConversationMessage.id.desc())
            .limit(limit)
        )
        return list(reversed(result.scalars().all()))

    async def complete_assistant(
        self,
        *,
        message: ConversationMessage,
        content: str,
        insufficient_evidence: bool,
        provider: str | None,
        model: str | None,
        prompt_version: str,
        input_tokens: int | None,
        output_tokens: int | None,
    ) -> ConversationMessage:
        now = datetime.now(UTC)
        message.content = content
        message.status = ConversationMessageStatus.COMPLETED
        message.insufficient_evidence = insufficient_evidence
        message.generation_provider = provider
        message.generation_model = model
        message.prompt_version = prompt_version
        message.input_tokens = input_tokens
        message.output_tokens = output_tokens
        message.error_category = None
        message.completed_at = now
        await self.session.flush()
        await self.session.refresh(message)
        return message

    async def mark_failed(
        self,
        *,
        message: ConversationMessage,
        error_category: str,
    ) -> ConversationMessage:
        message.status = ConversationMessageStatus.FAILED
        message.error_category = error_category[:100]
        await self.session.flush()
        await self.session.refresh(message)
        return message

    async def mark_pending_for_retry(self, message: ConversationMessage) -> ConversationMessage:
        message.status = ConversationMessageStatus.PENDING
        message.error_category = None
        message.content = ""
        await self.session.flush()
        await self.session.refresh(message)
        return message


class MessageCitationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_many(self, citations: Sequence[MessageCitation]) -> None:
        self.session.add_all(list(citations))
        await self.session.flush()
