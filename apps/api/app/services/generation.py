from __future__ import annotations

import asyncio
import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, cast

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.core.config import Settings
from app.core.exceptions import (
    GenerationConfigurationError,
    GenerationProviderError,
    GenerationResponseError,
)


class GroundedAnswerSegmentModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1)
    source_ids: list[str]

    @field_validator("text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Segment text cannot be empty")
        return stripped

    @field_validator("source_ids")
    @classmethod
    def dedupe_source_ids(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(source_id.strip() for source_id in value if source_id.strip()))


class GroundedAnswerOutputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    insufficient_evidence: bool
    segments: list[GroundedAnswerSegmentModel]

    @field_validator("segments")
    @classmethod
    def limit_segments(
        cls,
        value: list[GroundedAnswerSegmentModel],
    ) -> list[GroundedAnswerSegmentModel]:
        if len(value) > 20:
            raise ValueError("Too many answer segments")
        return value


@dataclass(frozen=True)
class GroundedConversationMessage:
    role: str
    content: str


@dataclass(frozen=True)
class GroundedGenerationSource:
    source_id: str
    document_name: str
    sequence_number: int
    content: str


@dataclass(frozen=True)
class GroundedGenerationRequest:
    system_instructions: str
    question: str
    sources: list[GroundedGenerationSource]
    maximum_output_tokens: int
    temperature: float
    metadata: dict[str, str]
    conversation_history: list[GroundedConversationMessage] = field(default_factory=list)


@dataclass(frozen=True)
class GroundedGenerationResult:
    output: GroundedAnswerOutputModel
    provider: str
    model: str
    input_tokens: int | None
    output_tokens: int | None
    finish_reason: str | None
    request_id: str | None


class GenerationProvider(Protocol):
    @property
    def provider_name(self) -> str: ...

    @property
    def model_name(self) -> str: ...

    async def generate_grounded_answer(
        self,
        request: GroundedGenerationRequest,
    ) -> GroundedGenerationResult: ...


class FakeGenerationProvider:
    def __init__(self, *, model_name: str = "fake-generation-model") -> None:
        self._model_name = model_name
        self.requests: list[GroundedGenerationRequest] = []

    @property
    def provider_name(self) -> str:
        return "fake"

    @property
    def model_name(self) -> str:
        return self._model_name

    async def generate_grounded_answer(
        self,
        request: GroundedGenerationRequest,
    ) -> GroundedGenerationResult:
        self.requests.append(request)
        if not request.sources:
            output = GroundedAnswerOutputModel(insufficient_evidence=True, segments=[])
        else:
            first_source = request.sources[0]
            output = GroundedAnswerOutputModel(
                insufficient_evidence=False,
                segments=[
                    GroundedAnswerSegmentModel(
                        text=fake_grounded_answer_text(first_source.content),
                        source_ids=[first_source.source_id],
                    )
                ],
            )
        return GroundedGenerationResult(
            output=output,
            provider=self.provider_name,
            model=self.model_name,
            input_tokens=estimate_tokens(request.question)
            + sum(estimate_tokens(message.content) for message in request.conversation_history)
            + sum(estimate_tokens(source.content) for source in request.sources),
            output_tokens=sum(estimate_tokens(segment.text) for segment in output.segments),
            finish_reason="stop",
            request_id="fake-generation-request",
        )


class OpenAIGenerationProvider:
    def __init__(self, settings: Settings) -> None:
        if not settings.openai_api_key:
            raise GenerationConfigurationError("OPENAI_API_KEY is required for OpenAI generation")
        try:
            from openai import AsyncOpenAI
        except ImportError as exc:
            raise GenerationConfigurationError("The openai package is not installed") from exc

        self._client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            timeout=settings.generation_request_timeout_seconds,
        )
        self._model_name = settings.generation_model
        self._max_retries = settings.generation_max_retries

    @property
    def provider_name(self) -> str:
        return "openai"

    @property
    def model_name(self) -> str:
        return self._model_name

    async def generate_grounded_answer(
        self,
        request: GroundedGenerationRequest,
    ) -> GroundedGenerationResult:
        attempt = 0
        while True:
            try:
                text_format = {
                    "format": {
                        "type": "json_schema",
                        "name": "grounded_answer",
                        "schema": GroundedAnswerOutputModel.model_json_schema(),
                        "strict": True,
                    }
                }
                messages = [
                    {"role": "system", "content": request.system_instructions},
                    {"role": "user", "content": build_user_message(request)},
                ]
                response_create = cast(Any, self._client.responses.create)
                if request.temperature > 0:
                    response = await response_create(
                        model=self.model_name,
                        input=messages,
                        text=text_format,
                        max_output_tokens=request.maximum_output_tokens,
                        temperature=request.temperature,
                    )
                else:
                    response = await response_create(
                        model=self.model_name,
                        input=messages,
                        text=text_format,
                        max_output_tokens=request.maximum_output_tokens,
                    )
                output = parse_grounded_output(extract_response_text(response))
                usage = getattr(response, "usage", None)
                return GroundedGenerationResult(
                    output=output,
                    provider=self.provider_name,
                    model=getattr(response, "model", None) or self.model_name,
                    input_tokens=safe_int(getattr(usage, "input_tokens", None)),
                    output_tokens=safe_int(getattr(usage, "output_tokens", None)),
                    finish_reason=extract_finish_reason(response),
                    request_id=getattr(response, "id", None),
                )
            except GenerationResponseError:
                raise
            except ValidationError as exc:
                raise GenerationResponseError(
                    "Generation provider returned output that failed schema validation",
                    category="schema_validation_failed",
                ) from exc
            except Exception as exc:
                category = self._error_category(exc)
                if (
                    category in {"rate_limited", "provider_unavailable", "timeout"}
                    and attempt < self._max_retries
                ):
                    await asyncio.sleep(min(2**attempt, 8) + (attempt * 0.1))
                    attempt += 1
                    continue
                raise GenerationProviderError(
                    "Generation provider request failed",
                    category=category,
                ) from exc

    def _error_category(self, exc: Exception) -> str:
        status_code = getattr(exc, "status_code", None)
        name = exc.__class__.__name__.lower()
        if "timeout" in name:
            return "timeout"
        if status_code == 429:
            return "rate_limited"
        if status_code in {500, 502, 503, 504}:
            return "provider_unavailable"
        if status_code in {400, 404, 422}:
            return "invalid_input"
        if status_code in {401, 403}:
            return "invalid_configuration"
        return "provider_error"


def build_generation_provider(settings: Settings) -> GenerationProvider:
    if settings.generation_provider == "fake":
        return FakeGenerationProvider(model_name=settings.generation_model)
    if settings.generation_provider == "openai":
        return OpenAIGenerationProvider(settings)
    raise GenerationConfigurationError("Unsupported generation provider")


def build_user_message(request: GroundedGenerationRequest) -> str:
    sources = "\n\n".join(format_source(source) for source in request.sources)
    history = "\n\n".join(
        format_history_message(message) for message in request.conversation_history
    )
    history_block = f"Conversation context, not factual evidence:\n{history}\n\n" if history else ""
    return (
        f"{history_block}"
        "Question:\n"
        f"{request.question}\n\n"
        "Authorized source excerpts:\n"
        f"{sources}\n\n"
        "Return only JSON that matches the required schema."
    )


def format_source(source: GroundedGenerationSource) -> str:
    return (
        f'<SOURCE id="{source.source_id}">\n'
        f"Document: {source.document_name}\n"
        f"Chunk: {source.sequence_number}\n"
        "Content:\n"
        f"{source.content}\n"
        f'</SOURCE id="{source.source_id}">'
    )


def format_history_message(message: GroundedConversationMessage) -> str:
    role = "User" if message.role == "user" else "Assistant"
    return f'<HISTORY role="{role}">\n{message.content}\n</HISTORY>'


def parse_grounded_output(raw_text: str) -> GroundedAnswerOutputModel:
    if not raw_text.strip():
        raise GenerationResponseError(
            "Generation provider returned empty output",
            category="empty_output",
        )
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise GenerationResponseError(
            "Generation provider returned malformed JSON",
            category="malformed_json",
        ) from exc
    return GroundedAnswerOutputModel.model_validate(parsed)


def extract_response_text(response: object) -> str:
    output_text = getattr(response, "output_text", None)
    if isinstance(output_text, str) and output_text.strip():
        return output_text

    output = getattr(response, "output", None)
    if not isinstance(output, Sequence):
        return ""

    parts: list[str] = []
    for item in output:
        content = getattr(item, "content", None)
        if not isinstance(content, Sequence):
            continue
        for content_item in content:
            text = getattr(content_item, "text", None)
            if isinstance(text, str):
                parts.append(text)
    return "".join(parts)


def extract_finish_reason(response: object) -> str | None:
    output = getattr(response, "output", None)
    if not isinstance(output, Sequence) or not output:
        return None
    last_item = output[-1]
    finish_reason = getattr(last_item, "finish_reason", None)
    if isinstance(finish_reason, str):
        return finish_reason
    status = getattr(last_item, "status", None)
    return status if isinstance(status, str) else None


def estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


def safe_int(value: object) -> int | None:
    return value if isinstance(value, int) and value >= 0 else None


def fake_grounded_answer_text(content: str) -> str:
    first_line = next((line.strip() for line in content.splitlines() if line.strip()), "")
    return first_line[:240] or "The selected source contains relevant evidence."
