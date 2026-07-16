from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    ConflictError,
    ContextDeskError,
    InvalidRequestError,
    ResourceNotFoundError,
)
from app.models.conversation import (
    Conversation,
    ConversationMessage,
    ConversationMessageRole,
    ConversationMessageStatus,
    MessageCitation,
)
from app.repositories.conversations import (
    ConversationMessageRepository,
    ConversationRepository,
    MessageCitationRepository,
)
from app.services.conversation_query import (
    ChatHistoryMessage,
    ConversationQueryPreparer,
    collapse_whitespace,
    select_bounded_history,
)
from app.services.conversations import (
    DEFAULT_CONVERSATION_TITLE,
    assert_active_conversation,
    deterministic_title,
    utc_now,
)
from app.services.rag_answers import (
    RAGAnswerResult,
    RAGAnswerService,
    RAGConversationHistoryMessage,
)


@dataclass(frozen=True)
class ChatSendResult:
    user_message: ConversationMessage
    assistant_message: ConversationMessage


class ChatMessageService:
    def __init__(
        self,
        session: AsyncSession,
        conversation_repository: ConversationRepository | None = None,
        message_repository: ConversationMessageRepository | None = None,
        citation_repository: MessageCitationRepository | None = None,
        rag_service: RAGAnswerService | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.conversation_repository = conversation_repository or ConversationRepository(session)
        self.message_repository = message_repository or ConversationMessageRepository(session)
        self.citation_repository = citation_repository or MessageCitationRepository(session)
        self.rag_service = rag_service or RAGAnswerService(session, settings=self.settings)
        self.query_preparer = ConversationQueryPreparer(
            max_query_characters=self.settings.semantic_search_max_query_characters
        )

    async def send_message(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        user_id: UUID,
        content: str,
        client_message_id: str,
        document_ids: list[UUID] | None = None,
    ) -> ChatSendResult:
        prepared_content = self.validate_user_content(content)
        prepared_client_id = self.validate_client_message_id(client_message_id)
        existing = await self.message_repository.get_by_client_message_id(
            organization_id=organization_id,
            conversation_id=conversation_id,
            client_message_id=prepared_client_id,
        )
        if existing is not None:
            return await self._handle_idempotent_duplicate(
                organization_id=organization_id,
                existing_user_message=existing,
                content=prepared_content,
            )

        try:
            conversation = await self._load_active_conversation_for_write(
                organization_id=organization_id,
                conversation_id=conversation_id,
            )
            if (
                self.settings.chat_allow_one_active_generation
                and await self.message_repository.has_pending_assistant(
                    organization_id=organization_id,
                    conversation_id=conversation_id,
                )
            ):
                raise ConflictError("Another assistant response is already pending")

            user_message = await self.message_repository.create(
                ConversationMessage(
                    organization_id=organization_id,
                    conversation_id=conversation_id,
                    user_id=user_id,
                    role=ConversationMessageRole.USER,
                    status=ConversationMessageStatus.COMPLETED,
                    content=prepared_content,
                    client_message_id=prepared_client_id,
                    completed_at=utc_now(),
                )
            )
            assistant_message = await self.message_repository.create(
                ConversationMessage(
                    organization_id=organization_id,
                    conversation_id=conversation_id,
                    user_id=None,
                    role=ConversationMessageRole.ASSISTANT,
                    status=ConversationMessageStatus.PENDING,
                    content="",
                    in_reply_to_message_id=user_message.id,
                )
            )
            if conversation.title == DEFAULT_CONVERSATION_TITLE:
                conversation.title = deterministic_title(
                    prepared_content,
                    self.settings.chat_max_title_characters,
                )
            await self.conversation_repository.touch_last_message_at(conversation_id)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

        return await self._run_and_persist_assistant(
            organization_id=organization_id,
            conversation_id=conversation_id,
            user_id=user_id,
            user_message=user_message,
            assistant_message=assistant_message,
            document_ids=document_ids,
        )

    async def retry_assistant_message(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        user_id: UUID,
        assistant_message_id: UUID,
        document_ids: list[UUID] | None = None,
    ) -> ChatSendResult:
        try:
            conversation = await self._load_active_conversation_for_write(
                organization_id=organization_id,
                conversation_id=conversation_id,
            )
            _ = conversation
            assistant_message = await self.message_repository.get_by_id_for_organization(
                organization_id=organization_id,
                message_id=assistant_message_id,
                for_update=True,
            )
            if assistant_message is None or assistant_message.conversation_id != conversation_id:
                raise ResourceNotFoundError("Message", str(assistant_message_id))
            if assistant_message.role != ConversationMessageRole.ASSISTANT:
                raise ConflictError("Only assistant messages can be retried")
            if assistant_message.status != ConversationMessageStatus.FAILED:
                raise ConflictError("Only failed assistant messages can be retried")
            if assistant_message.in_reply_to_message_id is None:
                raise ConflictError("Assistant message is not linked to a user message")
            if (
                self.settings.chat_allow_one_active_generation
                and await self.message_repository.has_pending_assistant(
                    organization_id=organization_id,
                    conversation_id=conversation_id,
                )
            ):
                raise ConflictError("Another assistant response is already pending")
            user_message = await self.message_repository.get_by_id_for_organization(
                organization_id=organization_id,
                message_id=assistant_message.in_reply_to_message_id,
            )
            if user_message is None:
                raise ResourceNotFoundError(
                    "Message", str(assistant_message.in_reply_to_message_id)
                )
            assistant_message = await self.message_repository.mark_pending_for_retry(
                assistant_message
            )
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

        return await self._run_and_persist_assistant(
            organization_id=organization_id,
            conversation_id=conversation_id,
            user_id=user_id,
            user_message=user_message,
            assistant_message=assistant_message,
            document_ids=document_ids,
        )

    async def list_messages(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        limit: int | None,
        offset: int,
    ) -> list[ConversationMessage]:
        await self._load_conversation(
            organization_id=organization_id, conversation_id=conversation_id
        )
        return list(
            await self.message_repository.list_for_conversation(
                organization_id=organization_id,
                conversation_id=conversation_id,
                limit=self.clamp_limit(limit),
                offset=offset,
            )
        )

    async def _run_and_persist_assistant(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        user_id: UUID,
        user_message: ConversationMessage,
        assistant_message: ConversationMessage,
        document_ids: list[UUID] | None,
    ) -> ChatSendResult:
        try:
            history = await self._select_history(
                organization_id=organization_id,
                conversation_id=conversation_id,
                current_user_message_id=user_message.id,
            )
            retrieval_query = self.query_preparer.prepare(
                current_question=user_message.content,
                history=history,
            )
            rag_result = await self.rag_service.answer_question(
                organization_id=organization_id,
                question=user_message.content,
                retrieval_query=retrieval_query,
                conversation_history=[
                    RAGConversationHistoryMessage(role=message.role, content=message.content)
                    for message in history
                ],
                requested_by_user_id=user_id,
                document_ids=document_ids,
            )
            assistant_message = await self._complete_assistant_message(
                organization_id=organization_id,
                conversation_id=conversation_id,
                assistant_message_id=assistant_message.id,
                rag_result=rag_result,
            )
            return ChatSendResult(user_message=user_message, assistant_message=assistant_message)
        except Exception as exc:
            await self._mark_assistant_failed(
                organization_id=organization_id,
                assistant_message_id=assistant_message.id,
                category=sanitized_error_category(exc),
            )
            raise

    async def _complete_assistant_message(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        assistant_message_id: UUID,
        rag_result: RAGAnswerResult,
    ) -> ConversationMessage:
        try:
            assistant_message = await self.message_repository.get_by_id_for_organization(
                organization_id=organization_id,
                message_id=assistant_message_id,
                for_update=True,
            )
            if assistant_message is None:
                raise ResourceNotFoundError("Message", str(assistant_message_id))
            if assistant_message.status != ConversationMessageStatus.PENDING:
                raise ConflictError("Assistant message is no longer pending")
            if not rag_result.insufficient_evidence and not rag_result.citations:
                raise ConflictError("Completed factual assistant response requires citations")
            assistant_message = await self.message_repository.complete_assistant(
                message=assistant_message,
                content=rag_result.answer,
                insufficient_evidence=rag_result.insufficient_evidence,
                provider=rag_result.metadata.provider,
                model=rag_result.metadata.model,
                prompt_version=rag_result.metadata.prompt_version,
                input_tokens=rag_result.metadata.input_tokens,
                output_tokens=rag_result.metadata.output_tokens,
            )
            await self.citation_repository.create_many(
                [
                    MessageCitation(
                        organization_id=organization_id,
                        message_id=assistant_message.id,
                        source_number=citation.number,
                        source_id=citation.source_id,
                        document_id=citation.document_id,
                        document_chunk_id=citation.chunk_id,
                        document_name_snapshot=citation.document_name,
                        sequence_number=citation.sequence_number,
                        content_preview=citation.content_preview[:1000],
                        start_offset=citation.start_offset,
                        end_offset=citation.end_offset,
                        similarity=citation.similarity,
                    )
                    for citation in rag_result.citations
                ]
            )
            await self.conversation_repository.touch_last_message_at(conversation_id)
            await self.session.commit()
            refreshed = await self.message_repository.get_by_id_for_organization(
                organization_id=organization_id,
                message_id=assistant_message.id,
                with_citations=True,
            )
            if refreshed is None:
                raise ResourceNotFoundError("Message", str(assistant_message.id))
            return refreshed
        except Exception:
            await self.session.rollback()
            raise

    async def _mark_assistant_failed(
        self,
        *,
        organization_id: UUID,
        assistant_message_id: UUID,
        category: str,
    ) -> None:
        try:
            message = await self.message_repository.get_by_id_for_organization(
                organization_id=organization_id,
                message_id=assistant_message_id,
                for_update=True,
            )
            if message is not None and message.status == ConversationMessageStatus.PENDING:
                await self.message_repository.mark_failed(message=message, error_category=category)
                await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    async def _handle_idempotent_duplicate(
        self,
        *,
        organization_id: UUID,
        existing_user_message: ConversationMessage,
        content: str,
    ) -> ChatSendResult:
        if existing_user_message.content != content:
            raise ConflictError("client_message_id was already used with different content")
        assistant_message = await self.message_repository.get_assistant_reply(
            organization_id=organization_id,
            user_message_id=existing_user_message.id,
            with_citations=True,
        )
        if assistant_message is None:
            raise ConflictError("Existing user message does not have an assistant response")
        return ChatSendResult(
            user_message=existing_user_message, assistant_message=assistant_message
        )

    async def _select_history(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
        current_user_message_id: UUID,
    ) -> list[ChatHistoryMessage]:
        recent = await self.message_repository.list_recent_completed_for_history(
            organization_id=organization_id,
            conversation_id=conversation_id,
            limit=max(self.settings.chat_max_history_messages * 2, 1),
        )
        history = [
            ChatHistoryMessage(role=message.role.value, content=message.content)
            for message in recent
            if message.id != current_user_message_id and message.content.strip()
        ]
        return select_bounded_history(
            messages=history,
            max_messages=self.settings.chat_max_history_messages,
            max_tokens=self.settings.chat_max_history_tokens,
        )

    async def _load_active_conversation_for_write(
        self,
        *,
        organization_id: UUID,
        conversation_id: UUID,
    ) -> Conversation:
        conversation = await self.conversation_repository.get_by_id_for_organization(
            organization_id=organization_id,
            conversation_id=conversation_id,
            for_update=True,
        )
        if conversation is None:
            raise ResourceNotFoundError("Conversation", str(conversation_id))
        assert_active_conversation(conversation)
        return conversation

    async def _load_conversation(
        self, *, organization_id: UUID, conversation_id: UUID
    ) -> Conversation:
        conversation = await self.conversation_repository.get_by_id_for_organization(
            organization_id=organization_id,
            conversation_id=conversation_id,
        )
        if conversation is None:
            raise ResourceNotFoundError("Conversation", str(conversation_id))
        return conversation

    def validate_user_content(self, content: str) -> str:
        prepared = collapse_whitespace(content)
        if not prepared:
            raise InvalidRequestError("Message content cannot be empty")
        if len(prepared) > self.settings.chat_max_user_message_characters:
            raise InvalidRequestError("Message content is too long")
        return prepared

    def validate_client_message_id(self, client_message_id: str) -> str:
        prepared = client_message_id.strip()
        if not prepared:
            raise InvalidRequestError("client_message_id is required")
        if len(prepared) > 120:
            raise InvalidRequestError("client_message_id is too long")
        return prepared

    def clamp_limit(self, limit: int | None) -> int:
        if limit is None:
            return self.settings.chat_default_page_size
        if limit <= 0:
            raise InvalidRequestError("Limit must be greater than 0")
        return min(limit, self.settings.chat_max_page_size)


def sanitized_error_category(exc: Exception) -> str:
    if isinstance(exc, ContextDeskError):
        category = getattr(exc, "category", None)
        if isinstance(category, str):
            return category[:100]
        return exc.__class__.__name__.replace("Error", "").lower()[:100]
    return "unexpected_error"
