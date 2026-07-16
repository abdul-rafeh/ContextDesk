from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import Float, bindparam, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document, DocumentEmbeddingStatus, DocumentStatus
from app.models.document_chunk import DocumentChunk
from app.repositories.document_chunks import EmbeddingConfiguration


@dataclass(frozen=True)
class RetrievedChunkRecord:
    chunk_id: UUID
    document_id: UUID
    organization_id: UUID
    sequence_number: int
    content: str
    content_hash: str
    start_offset: int
    end_offset: int
    distance: float
    document_display_name: str
    document_original_filename: str
    mime_type: str


class SemanticRetrievalRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def search_chunks(
        self,
        *,
        organization_id: UUID,
        query_embedding: Sequence[float],
        configuration: EmbeddingConfiguration,
        limit: int,
        document_ids: Sequence[UUID] | None = None,
    ) -> list[RetrievedChunkRecord]:
        distance = DocumentChunk.embedding.op("<=>", return_type=Float)(
            bindparam(
                "query_embedding",
                list(query_embedding),
                type_=Vector(configuration.dimensions),
            )
        ).label("cosine_distance")
        statement = (
            select(
                DocumentChunk.id,
                DocumentChunk.document_id,
                DocumentChunk.organization_id,
                DocumentChunk.sequence_number,
                DocumentChunk.content,
                DocumentChunk.content_hash,
                DocumentChunk.start_offset,
                DocumentChunk.end_offset,
                Document.display_name,
                Document.original_filename,
                Document.mime_type,
                distance,
            )
            .join(
                Document,
                (Document.id == DocumentChunk.document_id)
                & (Document.organization_id == organization_id),
            )
            .where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.embedding.is_not(None),
                DocumentChunk.embedding_provider == configuration.provider,
                DocumentChunk.embedding_model == configuration.model,
                DocumentChunk.embedding_dimensions == configuration.dimensions,
                DocumentChunk.embedding_version == configuration.version,
                Document.status == DocumentStatus.READY_FOR_EMBEDDING,
                Document.embedding_status == DocumentEmbeddingStatus.COMPLETED,
            )
            .order_by(
                distance.asc(),
                DocumentChunk.document_id.asc(),
                DocumentChunk.sequence_number.asc(),
                DocumentChunk.id.asc(),
            )
            .limit(limit)
        )
        if document_ids:
            statement = statement.where(DocumentChunk.document_id.in_(list(document_ids)))

        rows = (await self.session.execute(statement)).all()
        return [
            RetrievedChunkRecord(
                chunk_id=row.id,
                document_id=row.document_id,
                organization_id=row.organization_id,
                sequence_number=row.sequence_number,
                content=row.content,
                content_hash=row.content_hash,
                start_offset=row.start_offset,
                end_offset=row.end_offset,
                distance=float(row.cosine_distance),
                document_display_name=row.display_name,
                document_original_filename=row.original_filename,
                mime_type=row.mime_type,
            )
            for row in rows
        ]

    async def count_compatible_embeddings(
        self,
        *,
        organization_id: UUID,
        configuration: EmbeddingConfiguration,
        document_ids: Sequence[UUID] | None = None,
    ) -> int:
        statement = (
            select(DocumentChunk.id)
            .join(
                Document,
                (Document.id == DocumentChunk.document_id)
                & (Document.organization_id == organization_id),
            )
            .where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.embedding.is_not(None),
                DocumentChunk.embedding_provider == configuration.provider,
                DocumentChunk.embedding_model == configuration.model,
                DocumentChunk.embedding_dimensions == configuration.dimensions,
                DocumentChunk.embedding_version == configuration.version,
                Document.status == DocumentStatus.READY_FOR_EMBEDDING,
                Document.embedding_status == DocumentEmbeddingStatus.COMPLETED,
            )
            .limit(1)
        )
        if document_ids:
            statement = statement.where(DocumentChunk.document_id.in_(list(document_ids)))
        return 1 if (await self.session.execute(statement)).first() is not None else 0
