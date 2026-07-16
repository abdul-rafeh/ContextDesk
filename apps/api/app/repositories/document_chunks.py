from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document_chunk import DocumentChunk


@dataclass(frozen=True)
class EmbeddingConfiguration:
    provider: str
    model: str
    dimensions: int
    version: str


@dataclass(frozen=True)
class ChunkEmbeddingUpdate:
    chunk_id: UUID
    vector: list[float]


class DocumentChunkRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_by_document_for_organization(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        limit: int,
        offset: int,
    ) -> Sequence[DocumentChunk]:
        result = await self.session.execute(
            select(DocumentChunk)
            .where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.document_id == document_id,
            )
            .order_by(DocumentChunk.sequence_number.asc(), DocumentChunk.id.asc())
            .limit(limit)
            .offset(offset)
        )
        return result.scalars().all()

    async def count_by_document_for_organization(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> int:
        result = await self.session.execute(
            select(func.count(DocumentChunk.id)).where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.document_id == document_id,
            )
        )
        return int(result.scalar_one())

    async def count_current_by_document(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        document_content_id: UUID,
        chunking_strategy: str,
        chunking_version: str,
    ) -> int:
        result = await self.session.execute(
            select(func.count(DocumentChunk.id)).where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.document_id == document_id,
                DocumentChunk.document_content_id == document_content_id,
                DocumentChunk.chunking_strategy == chunking_strategy,
                DocumentChunk.chunking_version == chunking_version,
            )
        )
        return int(result.scalar_one())

    async def delete_by_document_for_organization(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> None:
        await self.session.execute(
            delete(DocumentChunk).where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.document_id == document_id,
            )
        )
        await self.session.flush()

    async def create_many(self, chunks: Sequence[DocumentChunk]) -> Sequence[DocumentChunk]:
        self.session.add_all(chunks)
        await self.session.flush()
        return chunks

    async def list_for_embedding(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> Sequence[DocumentChunk]:
        result = await self.session.execute(
            select(DocumentChunk)
            .where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.document_id == document_id,
            )
            .order_by(DocumentChunk.sequence_number.asc(), DocumentChunk.id.asc())
        )
        return result.scalars().all()

    async def list_missing_current_embeddings(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        configuration: EmbeddingConfiguration,
    ) -> Sequence[DocumentChunk]:
        result = await self.session.execute(
            select(DocumentChunk)
            .where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.document_id == document_id,
                (
                    (DocumentChunk.embedding.is_(None))
                    | DocumentChunk.embedding_provider.is_distinct_from(configuration.provider)
                    | DocumentChunk.embedding_model.is_distinct_from(configuration.model)
                    | DocumentChunk.embedding_dimensions.is_distinct_from(configuration.dimensions)
                    | DocumentChunk.embedding_version.is_distinct_from(configuration.version)
                ),
            )
            .order_by(DocumentChunk.sequence_number.asc(), DocumentChunk.id.asc())
        )
        return result.scalars().all()

    async def count_current_embeddings(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        configuration: EmbeddingConfiguration,
    ) -> int:
        result = await self.session.execute(
            select(func.count(DocumentChunk.id)).where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.document_id == document_id,
                DocumentChunk.embedding.is_not(None),
                DocumentChunk.embedding_provider == configuration.provider,
                DocumentChunk.embedding_model == configuration.model,
                DocumentChunk.embedding_dimensions == configuration.dimensions,
                DocumentChunk.embedding_version == configuration.version,
            )
        )
        return int(result.scalar_one())

    async def count_embedding_failures(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> int:
        result = await self.session.execute(
            select(func.count(DocumentChunk.id)).where(
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.document_id == document_id,
                DocumentChunk.embedding_error.is_not(None),
            )
        )
        return int(result.scalar_one())

    async def clear_embeddings_for_document(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
    ) -> None:
        chunks = await self.list_for_embedding(
            organization_id=organization_id,
            document_id=document_id,
        )
        for chunk in chunks:
            chunk.embedding = None
            chunk.embedding_provider = None
            chunk.embedding_model = None
            chunk.embedding_dimensions = None
            chunk.embedding_version = None
            chunk.embedded_at = None
            chunk.embedding_error = None
        await self.session.flush()

    async def update_embedding_batch(
        self,
        *,
        organization_id: UUID,
        document_id: UUID,
        updates: Sequence[ChunkEmbeddingUpdate],
        configuration: EmbeddingConfiguration,
    ) -> None:
        now = datetime.now(UTC)
        chunk_ids = [update.chunk_id for update in updates]
        chunks_by_id = {
            chunk.id: chunk
            for chunk in await self.list_for_embedding(
                organization_id=organization_id,
                document_id=document_id,
            )
            if chunk.id in chunk_ids
        }
        for update in updates:
            chunk = chunks_by_id[update.chunk_id]
            chunk.embedding = update.vector
            chunk.embedding_provider = configuration.provider
            chunk.embedding_model = configuration.model
            chunk.embedding_dimensions = configuration.dimensions
            chunk.embedding_version = configuration.version
            chunk.embedded_at = now
            chunk.embedding_error = None
        await self.session.flush()
