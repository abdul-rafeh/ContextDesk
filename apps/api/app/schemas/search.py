from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SemanticSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1)
    top_k: int | None = Field(default=None, ge=1)
    minimum_similarity: float | None = Field(default=None, ge=0.0, le=1.0)
    document_ids: list[UUID] | None = None

    @field_validator("query")
    @classmethod
    def strip_query(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Query cannot be empty")
        return stripped

    @field_validator("document_ids")
    @classmethod
    def dedupe_document_ids(cls, value: list[UUID] | None) -> list[UUID] | None:
        if value is None:
            return None
        return list(dict.fromkeys(value))


class SemanticSearchResult(BaseModel):
    chunk_id: UUID
    document_id: UUID
    document_name: str
    sequence_number: int
    content: str
    content_preview: str
    similarity: float
    start_offset: int
    end_offset: int


class SemanticSearchMetadata(BaseModel):
    result_count: int
    provider: str
    model: str
    dimensions: int
    pipeline_version: str
    top_k: int
    minimum_similarity: float
    duration_ms: int


class SemanticSearchResponse(BaseModel):
    query: str
    results: list[SemanticSearchResult]
    metadata: SemanticSearchMetadata
