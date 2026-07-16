from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.dependencies import (
    get_rag_answer_service,
    rate_limit_generation,
    require_organization_member,
)
from app.core.authorization import OrganizationAccessContext
from app.schemas.answers import (
    GroundedAnswerCitation,
    GroundedAnswerMetadata,
    GroundedAnswerRequest,
    GroundedAnswerResponse,
    GroundedAnswerSegment,
)
from app.services.rag_answers import RAGAnswerResult, RAGAnswerService

router = APIRouter(
    prefix="/organizations/{organization_id}/answers",
    tags=["answers"],
)


@router.post(
    "",
    response_model=GroundedAnswerResponse,
    status_code=status.HTTP_200_OK,
)
async def answer_question(
    organization_id: UUID,
    payload: GroundedAnswerRequest,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[RAGAnswerService, Depends(get_rag_answer_service)],
    _rate_limit: Annotated[None, Depends(rate_limit_generation)],
) -> GroundedAnswerResponse:
    _ = organization_id
    result = await service.answer_question(
        organization_id=access_context.organization.id,
        question=payload.question,
        requested_by_user_id=access_context.user.id,
        top_k=payload.top_k,
        minimum_similarity=payload.minimum_similarity,
        document_ids=payload.document_ids,
    )
    return _build_response(result)


def _build_response(result: RAGAnswerResult) -> GroundedAnswerResponse:
    return GroundedAnswerResponse(
        question=result.question,
        answer=result.answer,
        segments=[
            GroundedAnswerSegment(
                text=segment.text,
                citation_numbers=segment.citation_numbers,
            )
            for segment in result.segments
        ],
        insufficient_evidence=result.insufficient_evidence,
        citations=[
            GroundedAnswerCitation(
                number=citation.number,
                source_id=citation.source_id,
                document_id=citation.document_id,
                document_name=citation.document_name,
                chunk_id=citation.chunk_id,
                sequence_number=citation.sequence_number,
                content_preview=citation.content_preview,
                similarity=citation.similarity,
                start_offset=citation.start_offset,
                end_offset=citation.end_offset,
            )
            for citation in result.citations
        ],
        metadata=GroundedAnswerMetadata(
            retrieved_chunks=result.metadata.retrieved_chunks,
            used_sources=result.metadata.used_sources,
            provider=result.metadata.provider,
            model=result.metadata.model,
            prompt_version=result.metadata.prompt_version,
            retrieval_duration_ms=result.metadata.retrieval_duration_ms,
            generation_duration_ms=result.metadata.generation_duration_ms,
            duration_ms=result.metadata.duration_ms,
            input_tokens=result.metadata.input_tokens,
            output_tokens=result.metadata.output_tokens,
            finish_reason=result.metadata.finish_reason,
        ),
    )
