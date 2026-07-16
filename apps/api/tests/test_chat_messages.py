from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.exceptions import ConflictError
from app.models.conversation import Conversation, ConversationMessage, ConversationStatus
from app.services.chat_messages import ChatMessageService
from app.services.conversations import DEFAULT_CONVERSATION_TITLE, utc_now
from app.services.rag_answers import RAGAnswerMetadata, RAGAnswerResult, RAGCitation


class FakeSession:
    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1


class FakeConversationRepository:
    def __init__(self, conversation: Conversation) -> None:
        self.conversation = conversation
        self.touches = 0

    async def get_by_id_for_organization(self, **kwargs: object) -> Conversation | None:
        if kwargs["organization_id"] != self.conversation.organization_id:
            return None
        return self.conversation

    async def touch_last_message_at(self, conversation_id: object, when: object = None) -> None:
        _ = conversation_id, when
        self.touches += 1


class FakeMessageRepository:
    def __init__(self) -> None:
        self.messages: list[ConversationMessage] = []

    async def create(self, message: ConversationMessage) -> ConversationMessage:
        message.id = uuid4()
        message.created_at = utc_now()
        message.updated_at = utc_now()
        self.messages.append(message)
        return message

    async def get_by_client_message_id(self, **kwargs: object) -> ConversationMessage | None:
        return next(
            (
                message
                for message in self.messages
                if message.client_message_id == kwargs["client_message_id"]
            ),
            None,
        )

    async def get_assistant_reply(self, **kwargs: object) -> ConversationMessage | None:
        return next(
            (
                message
                for message in self.messages
                if message.in_reply_to_message_id == kwargs["user_message_id"]
            ),
            None,
        )

    async def has_pending_assistant(self, **kwargs: object) -> bool:
        _ = kwargs
        return False

    async def list_recent_completed_for_history(
        self, **kwargs: object
    ) -> list[ConversationMessage]:
        _ = kwargs
        return [message for message in self.messages if message.status == "completed"]

    async def get_by_id_for_organization(self, **kwargs: object) -> ConversationMessage | None:
        return next(
            (message for message in self.messages if message.id == kwargs["message_id"]), None
        )

    async def complete_assistant(self, **kwargs: object) -> ConversationMessage:
        message = kwargs["message"]
        assert isinstance(message, ConversationMessage)
        message.content = str(kwargs["content"])
        message.status = "completed"  # type: ignore[assignment]
        message.insufficient_evidence = bool(kwargs["insufficient_evidence"])
        message.generation_provider = kwargs["provider"]  # type: ignore[assignment]
        message.generation_model = kwargs["model"]  # type: ignore[assignment]
        message.prompt_version = str(kwargs["prompt_version"])
        message.input_tokens = kwargs["input_tokens"]  # type: ignore[assignment]
        message.output_tokens = kwargs["output_tokens"]  # type: ignore[assignment]
        message.completed_at = utc_now()
        return message

    async def mark_failed(self, **kwargs: object) -> ConversationMessage:
        message = kwargs["message"]
        assert isinstance(message, ConversationMessage)
        message.status = "failed"  # type: ignore[assignment]
        message.error_category = str(kwargs["error_category"])
        return message


class FakeCitationRepository:
    def __init__(self) -> None:
        self.created: list[object] = []

    async def create_many(self, citations: object) -> None:
        self.created.extend(list(citations))  # type: ignore[arg-type]


class FakeRAGService:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    async def answer_question(self, **kwargs: object) -> RAGAnswerResult:
        self.calls.append(kwargs)
        document_id = uuid4()
        chunk_id = uuid4()
        return RAGAnswerResult(
            question=str(kwargs["question"]),
            answer="Employees receive 20 paid vacation days.",
            segments=[],
            insufficient_evidence=False,
            citations=[
                RAGCitation(
                    number=1,
                    source_id="S1",
                    document_id=document_id,
                    document_name="handbook.pdf",
                    chunk_id=chunk_id,
                    sequence_number=0,
                    content_preview="Employees receive 20 paid vacation days.",
                    similarity=0.91,
                    start_offset=0,
                    end_offset=39,
                )
            ],
            metadata=RAGAnswerMetadata(
                retrieved_chunks=1,
                used_sources=1,
                provider="fake",
                model="fake-model",
                prompt_version="v1",
                retrieval_duration_ms=1,
                generation_duration_ms=1,
                duration_ms=2,
                input_tokens=10,
                output_tokens=8,
                finish_reason="stop",
            ),
        )


def make_service() -> tuple[
    ChatMessageService, FakeMessageRepository, FakeCitationRepository, FakeRAGService
]:
    organization_id = uuid4()
    conversation = Conversation(
        id=uuid4(),
        organization_id=organization_id,
        created_by_user_id=uuid4(),
        title=DEFAULT_CONVERSATION_TITLE,
        status=ConversationStatus.ACTIVE,
    )
    message_repository = FakeMessageRepository()
    citation_repository = FakeCitationRepository()
    rag_service = FakeRAGService()
    settings = SimpleNamespace(
        semantic_search_max_query_characters=2000,
        chat_max_user_message_characters=4000,
        chat_allow_one_active_generation=True,
        chat_max_history_messages=12,
        chat_max_history_tokens=2000,
        chat_max_title_characters=80,
        chat_default_page_size=30,
        chat_max_page_size=100,
    )
    service = ChatMessageService(
        session=FakeSession(),  # type: ignore[arg-type]
        conversation_repository=FakeConversationRepository(conversation),  # type: ignore[arg-type]
        message_repository=message_repository,  # type: ignore[arg-type]
        citation_repository=citation_repository,  # type: ignore[arg-type]
        rag_service=rag_service,  # type: ignore[arg-type]
        settings=settings,  # type: ignore[arg-type]
    )
    return service, message_repository, citation_repository, rag_service


@pytest.mark.asyncio
async def test_send_message_persists_user_assistant_and_citations() -> None:
    service, message_repository, citation_repository, rag_service = make_service()
    conversation = service.conversation_repository.conversation  # type: ignore[attr-defined]

    result = await service.send_message(
        organization_id=conversation.organization_id,
        conversation_id=conversation.id,
        user_id=uuid4(),
        content="What is the vacation policy?",
        client_message_id="client-1",
    )

    assert result.user_message.content == "What is the vacation policy?"
    assert result.assistant_message.content == "Employees receive 20 paid vacation days."
    assert len(message_repository.messages) == 2
    assert len(citation_repository.created) == 1
    assert len(rag_service.calls) == 1
    assert conversation.title == "What is the vacation policy?"


@pytest.mark.asyncio
async def test_duplicate_client_message_id_returns_existing_result_without_generation() -> None:
    service, _message_repository, _citation_repository, rag_service = make_service()
    conversation = service.conversation_repository.conversation  # type: ignore[attr-defined]

    first = await service.send_message(
        organization_id=conversation.organization_id,
        conversation_id=conversation.id,
        user_id=uuid4(),
        content="What is the vacation policy?",
        client_message_id="client-1",
    )
    second = await service.send_message(
        organization_id=conversation.organization_id,
        conversation_id=conversation.id,
        user_id=uuid4(),
        content="What is the vacation policy?",
        client_message_id="client-1",
    )

    assert first.assistant_message.id == second.assistant_message.id
    assert len(rag_service.calls) == 1


@pytest.mark.asyncio
async def test_duplicate_client_message_id_with_different_content_conflicts() -> None:
    service, _message_repository, _citation_repository, _rag_service = make_service()
    conversation = service.conversation_repository.conversation  # type: ignore[attr-defined]

    await service.send_message(
        organization_id=conversation.organization_id,
        conversation_id=conversation.id,
        user_id=uuid4(),
        content="What is the vacation policy?",
        client_message_id="client-1",
    )

    with pytest.raises(ConflictError):
        await service.send_message(
            organization_id=conversation.organization_id,
            conversation_id=conversation.id,
            user_id=uuid4(),
            content="Different question",
            client_message_id="client-1",
        )
