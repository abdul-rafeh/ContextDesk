from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.dependencies import (
    get_semantic_retrieval_service,
    rate_limit_search,
    require_organization_member,
)
from app.core.authorization import OrganizationAccessContext
from app.schemas.search import (
    SemanticSearchMetadata,
    SemanticSearchRequest,
    SemanticSearchResponse,
    SemanticSearchResult,
)
from app.services.semantic_retrieval import SemanticRetrievalService, SemanticSearchResultSet

router = APIRouter(
    prefix="/organizations/{organization_id}/search",
    tags=["search"],
)


@router.post(
    "/semantic",
    response_model=SemanticSearchResponse,
    status_code=status.HTTP_200_OK,
)
async def semantic_search(
    organization_id: UUID,
    payload: SemanticSearchRequest,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
    service: Annotated[SemanticRetrievalService, Depends(get_semantic_retrieval_service)],
    _rate_limit: Annotated[None, Depends(rate_limit_search)],
) -> SemanticSearchResponse:
    _ = organization_id
    result_set = await service.search(
        organization_id=access_context.organization.id,
        query=payload.query,
        top_k=payload.top_k,
        minimum_similarity=payload.minimum_similarity,
        document_ids=payload.document_ids,
    )
    return _build_response(result_set)


def _build_response(result_set: SemanticSearchResultSet) -> SemanticSearchResponse:
    return SemanticSearchResponse(
        query=result_set.query,
        results=[
            SemanticSearchResult(
                chunk_id=result.chunk_id,
                document_id=result.document_id,
                document_name=result.document_name,
                sequence_number=result.sequence_number,
                content=result.content,
                content_preview=result.content_preview,
                similarity=result.similarity,
                start_offset=result.start_offset,
                end_offset=result.end_offset,
            )
            for result in result_set.results
        ],
        metadata=SemanticSearchMetadata(
            result_count=len(result_set.results),
            provider=result_set.provider,
            model=result_set.model,
            dimensions=result_set.dimensions,
            pipeline_version=result_set.pipeline_version,
            top_k=result_set.top_k,
            minimum_similarity=result_set.minimum_similarity,
            duration_ms=result_set.duration_ms,
        ),
    )
