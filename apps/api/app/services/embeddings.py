from __future__ import annotations

import asyncio
import hashlib
import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from app.core.config import Settings
from app.core.exceptions import (
    EmbeddingConfigurationError,
    EmbeddingProviderError,
    EmbeddingResponseError,
)


@dataclass(frozen=True)
class EmbeddingBatchResult:
    vectors: list[list[float]]
    provider: str
    model: str
    dimensions: int
    usage: dict[str, int]


class EmbeddingProvider(Protocol):
    @property
    def provider_name(self) -> str: ...

    @property
    def model_name(self) -> str: ...

    @property
    def dimensions(self) -> int: ...

    async def embed_texts(self, texts: Sequence[str]) -> EmbeddingBatchResult: ...


def validate_embedding_vectors(
    *,
    vectors: Sequence[Sequence[float]],
    expected_count: int,
    expected_dimensions: int,
) -> list[list[float]]:
    if len(vectors) != expected_count:
        raise EmbeddingResponseError(
            "Embedding provider returned an unexpected number of vectors",
            category="unexpected_vector_count",
        )
    validated: list[list[float]] = []
    for vector in vectors:
        if len(vector) == 0:
            raise EmbeddingResponseError("Embedding provider returned an empty vector")
        if len(vector) != expected_dimensions:
            raise EmbeddingResponseError(
                "Embedding provider returned an unexpected vector dimension",
                category="unexpected_vector_dimension",
            )
        converted = [float(value) for value in vector]
        if any(not math.isfinite(value) for value in converted):
            raise EmbeddingResponseError(
                "Embedding provider returned a non-finite vector value",
                category="non_finite_vector",
            )
        validated.append(converted)
    return validated


class FakeEmbeddingProvider:
    def __init__(
        self,
        *,
        model_name: str = "fake-embedding-model",
        dimensions: int = 1536,
    ) -> None:
        self._model_name = model_name
        self._dimensions = dimensions

    @property
    def provider_name(self) -> str:
        return "fake"

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimensions(self) -> int:
        return self._dimensions

    async def embed_texts(self, texts: Sequence[str]) -> EmbeddingBatchResult:
        vectors = [self._vector_for_text(text) for text in texts]
        return EmbeddingBatchResult(
            vectors=validate_embedding_vectors(
                vectors=vectors,
                expected_count=len(texts),
                expected_dimensions=self.dimensions,
            ),
            provider=self.provider_name,
            model=self.model_name,
            dimensions=self.dimensions,
            usage={"input_count": len(texts)},
        )

    def _vector_for_text(self, text: str) -> list[float]:
        seed = hashlib.sha256(text.encode("utf-8")).digest()
        values: list[float] = []
        counter = 0
        while len(values) < self.dimensions:
            digest = hashlib.sha256(seed + counter.to_bytes(4, "big")).digest()
            for byte in digest:
                values.append((byte / 255.0) * 2.0 - 1.0)
                if len(values) == self.dimensions:
                    break
            counter += 1
        return values


class OpenAIEmbeddingProvider:
    def __init__(self, settings: Settings) -> None:
        if not settings.openai_api_key:
            raise EmbeddingConfigurationError("OPENAI_API_KEY is required for OpenAI embeddings")
        try:
            from openai import AsyncOpenAI
        except ImportError as exc:
            raise EmbeddingConfigurationError("The openai package is not installed") from exc

        self._client = AsyncOpenAI(api_key=settings.openai_api_key)
        self._model_name = settings.embedding_model
        self._dimensions = settings.embedding_dimensions
        self._max_retries = settings.embedding_max_retries

    @property
    def provider_name(self) -> str:
        return "openai"

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimensions(self) -> int:
        return self._dimensions

    async def embed_texts(self, texts: Sequence[str]) -> EmbeddingBatchResult:
        if any(not text.strip() for text in texts):
            raise EmbeddingProviderError(
                "Embedding input cannot be empty",
                category="invalid_input",
            )
        attempt = 0
        while True:
            try:
                response = await self._client.embeddings.create(
                    model=self.model_name,
                    input=list(texts),
                    dimensions=self.dimensions,
                    encoding_format="float",
                )
                vectors_by_index = {
                    item.index: item.embedding for item in response.data if item.index is not None
                }
                vectors = [vectors_by_index[index] for index in range(len(texts))]
                return EmbeddingBatchResult(
                    vectors=validate_embedding_vectors(
                        vectors=vectors,
                        expected_count=len(texts),
                        expected_dimensions=self.dimensions,
                    ),
                    provider=self.provider_name,
                    model=response.model or self.model_name,
                    dimensions=self.dimensions,
                    usage=self._extract_usage(response.usage),
                )
            except KeyError as exc:
                raise EmbeddingResponseError(
                    "Embedding provider returned unordered or missing vectors",
                    category="unexpected_vector_count",
                ) from exc
            except EmbeddingResponseError:
                raise
            except Exception as exc:
                category = self._error_category(exc)
                if (
                    category in {"rate_limited", "provider_unavailable"}
                    and attempt < self._max_retries
                ):
                    await asyncio.sleep(min(2**attempt, 8) + (attempt * 0.1))
                    attempt += 1
                    continue
                raise EmbeddingProviderError(
                    "Embedding provider request failed",
                    category=category,
                ) from exc

    def _extract_usage(self, usage: object) -> dict[str, int]:
        if usage is None:
            return {}
        input_tokens = getattr(usage, "prompt_tokens", None)
        total_tokens = getattr(usage, "total_tokens", None)
        metadata: dict[str, int] = {}
        if isinstance(input_tokens, int):
            metadata["input_tokens"] = input_tokens
        if isinstance(total_tokens, int):
            metadata["total_tokens"] = total_tokens
        return metadata

    def _error_category(self, exc: Exception) -> str:
        status_code = getattr(exc, "status_code", None)
        if status_code == 429:
            return "rate_limited"
        if status_code in {500, 502, 503, 504}:
            return "provider_unavailable"
        if status_code in {400, 404, 422}:
            return "invalid_input"
        if status_code in {401, 403}:
            return "invalid_configuration"
        return "provider_error"


def build_embedding_provider(settings: Settings) -> EmbeddingProvider:
    if settings.embedding_provider == "fake":
        return FakeEmbeddingProvider(
            model_name=settings.embedding_model,
            dimensions=settings.embedding_dimensions,
        )
    if settings.embedding_provider == "openai":
        return OpenAIEmbeddingProvider(settings)
    raise EmbeddingConfigurationError("Unsupported embedding provider")
