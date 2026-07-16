from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies import (
    get_chat_message_service,
    get_conversation_service,
    rate_limit_generation,
    require_organization_member,
)
from app.core.authorization import OrganizationAccessContext
from app.core.config import Settings, get_settings
from app.core.exceptions import ConflictError
from app.models.conversation import Conversation, ConversationMessage, ConversationStatus
from app.schemas.conversation import (
    ChatRetryResponse,
    ChatSendResponse,
    ConversationCreate,
    ConversationListItem,
    ConversationMessageCreate,
    ConversationMessagePage,
    ConversationMessageRead,
    ConversationPage,
    ConversationRead,
    ConversationUpdate,
    MessageCitationRead,
)
from app.services.chat_messages import ChatMessageService, ChatSendResult
from app.services.conversations import ConversationPageResult, ConversationService

router = APIRouter(
    prefix="/organizations/{organization_id}/conversations",
    tags=["conversations"],
)


@router.post("", response_model=ConversationRead, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    organization_id: UUID,
    payload: ConversationCreate,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> ConversationRead:
    _ = organization_id
    conversation = await service.create_conversation(
        organization_id=access_context.organization.id,
        created_by_user_id=access_context.user.id,
        title=payload.title,
    )
    return conversation_response(conversation)


@router.get("", response_model=ConversationPage)
async def list_conversations(
    organization_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[ConversationService, Depends(get_conversation_service)],
    status_filter: Annotated[
        ConversationStatus | None, Query(alias="status")
    ] = ConversationStatus.ACTIVE,
    limit: Annotated[int | None, Query(ge=1)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ConversationPage:
    _ = organization_id
    page = await service.list_conversations(
        organization_id=access_context.organization.id,
        status=status_filter,
        limit=limit,
        offset=offset,
    )
    return conversation_page_response(page)


@router.get("/{conversation_id}", response_model=ConversationRead)
async def get_conversation(
    organization_id: UUID,
    conversation_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> ConversationRead:
    _ = organization_id
    conversation = await service.get_conversation(
        organization_id=access_context.organization.id,
        conversation_id=conversation_id,
    )
    return conversation_response(conversation)


@router.patch("/{conversation_id}", response_model=ConversationRead)
async def update_conversation(
    organization_id: UUID,
    conversation_id: UUID,
    payload: ConversationUpdate,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> ConversationRead:
    _ = organization_id
    conversation = await service.update_title(
        organization_id=access_context.organization.id,
        conversation_id=conversation_id,
        title=payload.title,
    )
    return conversation_response(conversation)


@router.post("/{conversation_id}/archive", response_model=ConversationRead)
async def archive_conversation(
    organization_id: UUID,
    conversation_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> ConversationRead:
    _ = organization_id
    conversation = await service.archive_conversation(
        organization_id=access_context.organization.id,
        conversation_id=conversation_id,
    )
    return conversation_response(conversation)


@router.get("/{conversation_id}/messages", response_model=ConversationMessagePage)
async def list_messages(
    organization_id: UUID,
    conversation_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[ChatMessageService, Depends(get_chat_message_service)],
    limit: Annotated[int | None, Query(ge=1)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ConversationMessagePage:
    _ = organization_id
    messages = await service.list_messages(
        organization_id=access_context.organization.id,
        conversation_id=conversation_id,
        limit=limit,
        offset=offset,
    )
    return ConversationMessagePage(
        messages=[message_response(message) for message in messages],
        limit=service.clamp_limit(limit),
        offset=offset,
    )


@router.post("/{conversation_id}/messages", response_model=ChatSendResponse)
async def send_message(
    organization_id: UUID,
    conversation_id: UUID,
    payload: ConversationMessageCreate,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[ChatMessageService, Depends(get_chat_message_service)],
    _rate_limit: Annotated[None, Depends(rate_limit_generation)],
) -> ChatSendResponse:
    _ = organization_id
    result = await service.send_message(
        organization_id=access_context.organization.id,
        conversation_id=conversation_id,
        user_id=access_context.user.id,
        content=payload.content,
        client_message_id=payload.client_message_id,
        document_ids=payload.document_ids,
    )
    return chat_response(result)


@router.post("/{conversation_id}/messages/stream", response_model=ChatSendResponse)
async def stream_message(
    organization_id: UUID,
    conversation_id: UUID,
    payload: ConversationMessageCreate,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[ChatMessageService, Depends(get_chat_message_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    _rate_limit: Annotated[None, Depends(rate_limit_generation)],
) -> ChatSendResponse:
    _ = (organization_id, conversation_id, payload, access_context, service)
    if not settings.chat_streaming_enabled:
        raise ConflictError("Chat streaming is disabled")
    raise ConflictError("Chat streaming is not implemented for the current generation provider")


@router.post("/{conversation_id}/messages/{message_id}/retry", response_model=ChatRetryResponse)
async def retry_message(
    organization_id: UUID,
    conversation_id: UUID,
    message_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[ChatMessageService, Depends(get_chat_message_service)],
) -> ChatRetryResponse:
    _ = organization_id
    result = await service.retry_assistant_message(
        organization_id=access_context.organization.id,
        conversation_id=conversation_id,
        user_id=access_context.user.id,
        assistant_message_id=message_id,
    )
    return ChatRetryResponse(
        user_message=message_response(result.user_message),
        assistant_message=message_response(result.assistant_message),
    )


def conversation_page_response(page: ConversationPageResult) -> ConversationPage:
    return ConversationPage(
        conversations=[
            ConversationListItem(
                **conversation_response(record.conversation).model_dump(),
                message_count=record.message_count,
            )
            for record in page.items
        ],
        limit=page.limit,
        offset=page.offset,
    )


def conversation_response(conversation: Conversation) -> ConversationRead:
    return ConversationRead(
        id=conversation.id,
        organization_id=conversation.organization_id,
        created_by_user_id=conversation.created_by_user_id,
        title=conversation.title,
        status=conversation.status,
        last_message_at=conversation.last_message_at,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


def chat_response(result: ChatSendResult) -> ChatSendResponse:
    return ChatSendResponse(
        user_message=message_response(result.user_message),
        assistant_message=message_response(result.assistant_message),
    )


def message_response(message: ConversationMessage) -> ConversationMessageRead:
    citations = list(message.__dict__.get("citations", []) or [])
    return ConversationMessageRead(
        id=message.id,
        organization_id=message.organization_id,
        conversation_id=message.conversation_id,
        user_id=message.user_id,
        in_reply_to_message_id=message.in_reply_to_message_id,
        role=message.role,
        status=message.status,
        content=message.content,
        client_message_id=message.client_message_id,
        error_category=message.error_category,
        insufficient_evidence=message.insufficient_evidence,
        generation_provider=message.generation_provider,
        generation_model=message.generation_model,
        prompt_version=message.prompt_version,
        input_tokens=message.input_tokens,
        output_tokens=message.output_tokens,
        citations=[
            MessageCitationRead(
                id=citation.id,
                source_number=citation.source_number,
                source_id=citation.source_id,
                document_id=citation.document_id,
                document_chunk_id=citation.document_chunk_id,
                document_name_snapshot=citation.document_name_snapshot,
                sequence_number=citation.sequence_number,
                content_preview=citation.content_preview,
                start_offset=citation.start_offset,
                end_offset=citation.end_offset,
                similarity=citation.similarity,
                created_at=citation.created_at,
            )
            for citation in citations
        ],
        created_at=message.created_at,
        updated_at=message.updated_at,
        completed_at=message.completed_at,
    )
