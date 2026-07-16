from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    EmbeddingResponseError,
    InvalidDocumentStateError,
    ResourceNotFoundError,
)
from app.repositories.document_chunks import EmbeddingConfiguration
from app.repositories.documents import DocumentRepository
from app.repositories.semantic_retrieval import RetrievedChunkRecord, SemanticRetrievalRepository
from app.services.embeddings import (
    EmbeddingProvider,
    build_embedding_provider,
    validate_embedding_vectors,
)


@dataclass(frozen=True)
class SemanticSearchQuery:
    query: str
    top_k: int
    minimum_similarity: float
    document_ids: list[UUID] | None = None


@dataclass(frozen=True)
class SemanticSearchResult:
    chunk_id: UUID
    document_id: UUID
    document_name: str
    sequence_number: int
    content: str
    content_preview: str
    similarity: float
    start_offset: int
    end_offset: int


@dataclass(frozen=True)
class SemanticSearchResultSet:
    query: str
    results: list[SemanticSearchResult]
    provider: str
    model: str
    dimensions: int
    pipeline_version: str
    top_k: int
    minimum_similarity: float
    duration_ms: int


def cosine_distance_to_similarity(distance: float) -> float:
    if not math.isfinite(distance):
        raise EmbeddingResponseError(
            "Retrieval returned a non-finite distance",
            category="non_finite_retrieval_score",
        )
    return max(0.0, min(1.0, 1.0 - distance))


class SemanticRetrievalService:
    def __init__(
        self,
        session: AsyncSession,
        retrieval_repository: SemanticRetrievalRepository | None = None,
        document_repository: DocumentRepository | None = None,
        settings: Settings | None = None,
        provider: EmbeddingProvider | None = None,
    ) -> None:
        self.session = session
        self.retrieval_repository = retrieval_repository or SemanticRetrievalRepository(session)
        self.document_repository = document_repository or DocumentRepository(session)
        self.settings = settings or get_settings()
        self.provider = provider
        self.configuration = EmbeddingConfiguration(
            provider=provider.provider_name
            if provider is not None
            else self.settings.embedding_provider,
            model=provider.model_name if provider is not None else self.settings.embedding_model,
            dimensions=provider.dimensions
            if provider is not None
            else self.settings.embedding_dimensions,
            version=self.settings.embedding_pipeline_version,
        )

    async def search(
        self,
        *,
        organization_id: UUID,
        query: str,
        top_k: int | None = None,
        minimum_similarity: float | None = None,
        document_ids: list[UUID] | None = None,
    ) -> SemanticSearchResultSet:
        started_at = datetime.now(UTC)
        request = await self._build_query(
            organization_id=organization_id,
            query=query,
            top_k=top_k,
            minimum_similarity=minimum_similarity,
            document_ids=document_ids,
        )
        compatible_count = await self.retrieval_repository.count_compatible_embeddings(
            organization_id=organization_id,
            configuration=self.configuration,
            document_ids=request.document_ids,
        )
        if compatible_count == 0:
            return self._result_set(request=request, records=[], started_at=started_at)

        query_embedding = await self._embed_query(request.query)
        records = await self.retrieval_repository.search_chunks(
            organization_id=organization_id,
            query_embedding=query_embedding,
            configuration=self.configuration,
            limit=self._candidate_limit(request.top_k),
            document_ids=request.document_ids,
        )
        results = self._rank_results(records=records, request=request)
        return self._result_set(request=request, records=results, started_at=started_at)

    def prepare_query_embedding_input(self, query: str) -> str:
        return query.strip()

    async def _build_query(
        self,
        *,
        organization_id: UUID,
        query: str,
        top_k: int | None,
        minimum_similarity: float | None,
        document_ids: list[UUID] | None,
    ) -> SemanticSearchQuery:
        prepared_query = self.prepare_query_embedding_input(query)
        if not prepared_query:
            raise InvalidDocumentStateError("Search query cannot be empty")
        if len(prepared_query) > self.settings.semantic_search_max_query_characters:
            raise InvalidDocumentStateError("Search query is too long")

        requested_top_k = top_k or self.settings.semantic_search_default_top_k
        if requested_top_k <= 0 or requested_top_k > self.settings.semantic_search_max_top_k:
            raise InvalidDocumentStateError("Search top_k is outside the configured bounds")

        threshold = (
            self.settings.semantic_search_default_min_similarity
            if minimum_similarity is None
            else minimum_similarity
        )
        if not 0.0 <= threshold <= 1.0:
            raise InvalidDocumentStateError("Search minimum_similarity must be between 0 and 1")

        scoped_document_ids = self._dedupe_document_ids(document_ids)
        if scoped_document_ids is not None:
            if len(scoped_document_ids) > self.settings.semantic_search_max_document_filters:
                raise InvalidDocumentStateError("Too many document filters")
            ready_count = await self.document_repository.count_ready_for_retrieval(
                organization_id=organization_id,
                document_ids=scoped_document_ids,
            )
            if ready_count != len(scoped_document_ids):
                raise ResourceNotFoundError("Document filter", "one or more documents")

        return SemanticSearchQuery(
            query=prepared_query,
            top_k=requested_top_k,
            minimum_similarity=threshold,
            document_ids=scoped_document_ids,
        )

    def _dedupe_document_ids(self, document_ids: list[UUID] | None) -> list[UUID] | None:
        if document_ids is None:
            return None
        return list(dict.fromkeys(document_ids))

    async def _embed_query(self, query: str) -> list[float]:
        result = await self._get_provider().embed_texts([query])
        return validate_embedding_vectors(
            vectors=result.vectors,
            expected_count=1,
            expected_dimensions=self.configuration.dimensions,
        )[0]

    def _rank_results(
        self,
        *,
        records: list[RetrievedChunkRecord],
        request: SemanticSearchQuery,
    ) -> list[RetrievedChunkRecord]:
        selected: list[RetrievedChunkRecord] = []
        per_document_counts: dict[UUID, int] = {}
        seen_chunks: set[UUID] = set()
        for record in records:
            if record.chunk_id in seen_chunks:
                continue
            similarity = cosine_distance_to_similarity(record.distance)
            if similarity < request.minimum_similarity:
                continue
            document_count = per_document_counts.get(record.document_id, 0)
            if document_count >= self.settings.semantic_search_max_results_per_document:
                continue
            selected.append(record)
            seen_chunks.add(record.chunk_id)
            per_document_counts[record.document_id] = document_count + 1
            if len(selected) == request.top_k:
                break
        return selected

    def _result_set(
        self,
        *,
        request: SemanticSearchQuery,
        records: list[RetrievedChunkRecord],
        started_at: datetime,
    ) -> SemanticSearchResultSet:
        duration_ms = int((datetime.now(UTC) - started_at).total_seconds() * 1000)
        return SemanticSearchResultSet(
            query=request.query,
            results=[
                SemanticSearchResult(
                    chunk_id=record.chunk_id,
                    document_id=record.document_id,
                    document_name=record.document_display_name,
                    sequence_number=record.sequence_number,
                    content=record.content,
                    content_preview=self._preview(record.content),
                    similarity=cosine_distance_to_similarity(record.distance),
                    start_offset=record.start_offset,
                    end_offset=record.end_offset,
                )
                for record in records
            ],
            provider=self.configuration.provider,
            model=self.configuration.model,
            dimensions=self.configuration.dimensions,
            pipeline_version=self.configuration.version,
            top_k=request.top_k,
            minimum_similarity=request.minimum_similarity,
            duration_ms=duration_ms,
        )

    def _candidate_limit(self, top_k: int) -> int:
        return min(
            top_k * self.settings.semantic_search_candidate_multiplier,
            self.settings.semantic_search_max_candidates,
        )

    def _preview(self, content: str, limit: int = 500) -> str:
        if len(content) <= limit:
            return content
        return f"{content[:limit].rstrip()}\n\n[Preview truncated]"

    def _get_provider(self) -> EmbeddingProvider:
        if self.provider is None:
            self.provider = build_embedding_provider(self.settings)
        return self.provider
