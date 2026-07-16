from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class GroundedAnswerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1)
    top_k: int | None = Field(default=None, ge=1)
    minimum_similarity: float | None = Field(default=None, ge=0.0, le=1.0)
    document_ids: list[UUID] | None = None

    @field_validator("question")
    @classmethod
    def strip_question(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Question cannot be empty")
        return stripped

    @field_validator("document_ids")
    @classmethod
    def dedupe_document_ids(cls, value: list[UUID] | None) -> list[UUID] | None:
        if value is None:
            return None
        return list(dict.fromkeys(value))


class GroundedAnswerSegment(BaseModel):
    text: str
    citation_numbers: list[int]


class GroundedAnswerCitation(BaseModel):
    number: int
    source_id: str
    document_id: UUID
    document_name: str
    chunk_id: UUID
    sequence_number: int
    content_preview: str
    similarity: float
    start_offset: int
    end_offset: int


class GroundedAnswerMetadata(BaseModel):
    retrieved_chunks: int
    used_sources: int
    provider: str | None
    model: str | None
    prompt_version: str
    retrieval_duration_ms: int
    generation_duration_ms: int
    duration_ms: int
    input_tokens: int | None
    output_tokens: int | None
    finish_reason: str | None


class GroundedAnswerResponse(BaseModel):
    question: str
    answer: str
    segments: list[GroundedAnswerSegment]
    insufficient_evidence: bool
    citations: list[GroundedAnswerCitation]
    metadata: GroundedAnswerMetadata
