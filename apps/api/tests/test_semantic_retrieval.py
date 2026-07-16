from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from app.core.exceptions import (
    EmbeddingResponseError,
    InvalidDocumentStateError,
    ResourceNotFoundError,
)
from app.repositories.semantic_retrieval import RetrievedChunkRecord
from app.services.embeddings import EmbeddingBatchResult
from app.services.semantic_retrieval import SemanticRetrievalService, cosine_distance_to_similarity


class FakeProvider:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    @property
    def provider_name(self) -> str:
        return "fake"

    @property
    def model_name(self) -> str:
        return "fake-model"

    @property
    def dimensions(self) -> int:
        return 3

    async def embed_texts(self, texts: list[str]) -> EmbeddingBatchResult:
        self.calls.append(texts)
        return EmbeddingBatchResult(
            vectors=[[1.0, 0.0, 0.0] for _text in texts],
            provider=self.provider_name,
            model=self.model_name,
            dimensions=self.dimensions,
            usage={"input_count": len(texts)},
        )


class FakeDocumentRepository:
    def __init__(self, ready_document_ids: set[UUID]) -> None:
        self.ready_document_ids = ready_document_ids
        self.calls = 0

    async def count_ready_for_retrieval(
        self,
        *,
        organization_id: UUID,
        document_ids: list[UUID],
    ) -> int:
        _ = organization_id
        self.calls += 1
        return len(
            [document_id for document_id in document_ids if document_id in self.ready_document_ids]
        )


class FakeRetrievalRepository:
    def __init__(self, records: list[RetrievedChunkRecord], compatible: bool = True) -> None:
        self.records = records
        self.compatible = compatible
        self.search_calls = 0
        self.last_limit: int | None = None
        self.last_document_ids: list[UUID] | None = None

    async def count_compatible_embeddings(
        self,
        *,
        organization_id: UUID,
        configuration: object,
        document_ids: list[UUID] | None = None,
    ) -> int:
        _ = organization_id, configuration, document_ids
        return 1 if self.compatible else 0

    async def search_chunks(
        self,
        *,
        organization_id: UUID,
        query_embedding: list[float],
        configuration: object,
        limit: int,
        document_ids: list[UUID] | None = None,
    ) -> list[RetrievedChunkRecord]:
        _ = organization_id, query_embedding, configuration
        self.search_calls += 1
        self.last_limit = limit
        self.last_document_ids = document_ids
        return self.records[:limit]


def make_settings() -> SimpleNamespace:
    return SimpleNamespace(
        embedding_provider="fake",
        embedding_model="fake-model",
        embedding_dimensions=3,
        embedding_pipeline_version="v1",
        semantic_search_default_top_k=3,
        semantic_search_max_top_k=5,
        semantic_search_default_min_similarity=0.0,
        semantic_search_max_query_characters=50,
        semantic_search_candidate_multiplier=3,
        semantic_search_max_candidates=10,
        semantic_search_max_document_filters=2,
        semantic_search_max_results_per_document=2,
    )


def make_record(
    *,
    document_id: UUID,
    sequence_number: int,
    distance: float,
    content: str = "Employees receive 20 vacation days.",
) -> RetrievedChunkRecord:
    return RetrievedChunkRecord(
        chunk_id=uuid4(),
        document_id=document_id,
        organization_id=uuid4(),
        sequence_number=sequence_number,
        content=content,
        content_hash="hash",
        start_offset=sequence_number * 100,
        end_offset=sequence_number * 100 + len(content),
        distance=distance,
        document_display_name="handbook.pdf",
        document_original_filename="handbook.pdf",
        mime_type="application/pdf",
    )


def make_service(
    records: list[RetrievedChunkRecord],
    *,
    provider: FakeProvider | None = None,
    ready_document_ids: set[UUID] | None = None,
    compatible: bool = True,
) -> tuple[SemanticRetrievalService, FakeProvider, FakeRetrievalRepository]:
    actual_provider = provider or FakeProvider()
    retrieval_repository = FakeRetrievalRepository(records, compatible=compatible)
    document_repository = FakeDocumentRepository(ready_document_ids or set())
    service = SemanticRetrievalService(
        session=None,  # type: ignore[arg-type]
        retrieval_repository=retrieval_repository,  # type: ignore[arg-type]
        document_repository=document_repository,  # type: ignore[arg-type]
        settings=make_settings(),  # type: ignore[arg-type]
        provider=actual_provider,
    )
    return service, actual_provider, retrieval_repository


def test_cosine_distance_to_similarity() -> None:
    assert cosine_distance_to_similarity(0.0) == 1.0
    assert cosine_distance_to_similarity(0.25) == 0.75
    assert cosine_distance_to_similarity(2.0) == 0.0
    with pytest.raises(EmbeddingResponseError):
        cosine_distance_to_similarity(float("nan"))


def test_retrieval_evaluation_fixture_is_synthetic_and_parseable() -> None:
    fixture = json.loads(
        (Path(__file__).parent / "fixtures" / "retrieval_evaluation.json").read_text()
    )

    assert fixture["cases"]
    assert all("query" in case for case in fixture["cases"])
    assert "Synthetic" in fixture["description"]


@pytest.mark.asyncio
async def test_search_returns_ranked_thresholded_results() -> None:
    document_id = uuid4()
    records = [
        make_record(document_id=document_id, sequence_number=0, distance=0.1),
        make_record(document_id=document_id, sequence_number=1, distance=0.4),
        make_record(document_id=uuid4(), sequence_number=0, distance=0.8),
    ]
    service, provider, repository = make_service(records)

    result = await service.search(
        organization_id=uuid4(),
        query=" vacation policy ",
        top_k=3,
        minimum_similarity=0.5,
    )

    assert [item.sequence_number for item in result.results] == [0, 1]
    assert result.results[0].similarity == pytest.approx(0.9)
    assert provider.calls == [["vacation policy"]]
    assert repository.last_limit == 9


@pytest.mark.asyncio
async def test_per_document_cap_is_applied_deterministically() -> None:
    document_id = uuid4()
    records = [
        make_record(document_id=document_id, sequence_number=0, distance=0.1),
        make_record(document_id=document_id, sequence_number=1, distance=0.2),
        make_record(document_id=document_id, sequence_number=2, distance=0.3),
        make_record(document_id=uuid4(), sequence_number=0, distance=0.4),
    ]
    service, _provider, _repository = make_service(records)

    result = await service.search(organization_id=uuid4(), query="benefits", top_k=4)

    assert [item.sequence_number for item in result.results] == [0, 1, 0]


@pytest.mark.asyncio
async def test_no_compatible_embeddings_returns_empty_without_provider_call() -> None:
    service, provider, repository = make_service([], compatible=False)

    result = await service.search(organization_id=uuid4(), query="anything")

    assert result.results == []
    assert provider.calls == []
    assert repository.search_calls == 0


@pytest.mark.asyncio
async def test_invalid_query_is_rejected_before_provider_call() -> None:
    provider = FakeProvider()
    service, _provider, _repository = make_service([], provider=provider)

    with pytest.raises(InvalidDocumentStateError):
        await service.search(organization_id=uuid4(), query=" " * 5)

    assert provider.calls == []


@pytest.mark.asyncio
async def test_cross_tenant_document_filter_fails_before_provider_call() -> None:
    provider = FakeProvider()
    requested_document_id = uuid4()
    service, _provider, _repository = make_service(
        [],
        provider=provider,
        ready_document_ids=set(),
    )

    with pytest.raises(ResourceNotFoundError):
        await service.search(
            organization_id=uuid4(),
            query="policy",
            document_ids=[requested_document_id],
        )

    assert provider.calls == []
