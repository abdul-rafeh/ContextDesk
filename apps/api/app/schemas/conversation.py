from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.conversation import (
    ConversationMessageRole,
    ConversationMessageStatus,
    ConversationStatus,
)


class ConversationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=120)


class ConversationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=120)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        return value.strip()


class ConversationRead(BaseModel):
    id: UUID
    organization_id: UUID
    created_by_user_id: UUID
    title: str
    status: ConversationStatus
    last_message_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ConversationListItem(ConversationRead):
    message_count: int


class ConversationPage(BaseModel):
    conversations: list[ConversationListItem]
    limit: int
    offset: int


class ConversationMessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1)
    client_message_id: str = Field(min_length=1, max_length=120)
    document_ids: list[UUID] | None = None

    @field_validator("content")
    @classmethod
    def strip_content(cls, value: str) -> str:
        return value.strip()

    @field_validator("document_ids")
    @classmethod
    def dedupe_document_ids(cls, value: list[UUID] | None) -> list[UUID] | None:
        if value is None:
            return None
        return list(dict.fromkeys(value))


class MessageCitationRead(BaseModel):
    id: UUID
    source_number: int
    source_id: str
    document_id: UUID
    document_chunk_id: UUID
    document_name_snapshot: str
    sequence_number: int
    content_preview: str
    start_offset: int
    end_offset: int
    similarity: float
    created_at: datetime


class ConversationMessageRead(BaseModel):
    id: UUID
    organization_id: UUID
    conversation_id: UUID
    user_id: UUID | None
    in_reply_to_message_id: UUID | None
    role: ConversationMessageRole
    status: ConversationMessageStatus
    content: str
    client_message_id: str | None
    error_category: str | None
    insufficient_evidence: bool
    generation_provider: str | None
    generation_model: str | None
    prompt_version: str | None
    input_tokens: int | None
    output_tokens: int | None
    citations: list[MessageCitationRead]
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class ConversationMessagePage(BaseModel):
    messages: list[ConversationMessageRead]
    limit: int
    offset: int


class ChatSendResponse(BaseModel):
    user_message: ConversationMessageRead
    assistant_message: ConversationMessageRead


class ChatRetryResponse(BaseModel):
    user_message: ConversationMessageRead
    assistant_message: ConversationMessageRead
