from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import jwt_verifier, parse_bearer_token
from app.core.authorization import OrganizationAccessContext, assert_role_at_least
from app.core.config import get_settings
from app.core.database import get_db_session
from app.core.exceptions import AuthorizationError
from app.core.rate_limit import rate_limiter
from app.models.organization_membership import OrganizationRole
from app.models.user import User
from app.repositories.organization_memberships import OrganizationMembershipRepository
from app.schemas.auth import AuthenticatedIdentity
from app.services.audit_logs import AuditLogService
from app.services.chat_messages import ChatMessageService
from app.services.conversations import ConversationService
from app.services.document_chunking import DocumentChunkingService
from app.services.document_embeddings import DocumentEmbeddingService
from app.services.document_processing import DocumentProcessingService
from app.services.document_storage import DocumentStorageService
from app.services.documents import DocumentService
from app.services.organization_memberships import OrganizationMembershipService
from app.services.organizations import OrganizationService
from app.services.rag_answers import RAGAnswerService
from app.services.semantic_retrieval import SemanticRetrievalService
from app.services.users import UserService

DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]


def get_organization_service(session: DatabaseSession) -> OrganizationService:
    return OrganizationService(session)


def get_user_service(session: DatabaseSession) -> UserService:
    return UserService(session)


def get_organization_membership_service(
    session: DatabaseSession,
) -> OrganizationMembershipService:
    return OrganizationMembershipService(session)


def get_document_storage_service() -> DocumentStorageService:
    return DocumentStorageService()


def get_document_service(
    session: DatabaseSession,
    storage_service: Annotated[DocumentStorageService, Depends(get_document_storage_service)],
) -> DocumentService:
    return DocumentService(session, storage_service=storage_service)


def get_document_processing_service(
    session: DatabaseSession,
    storage_service: Annotated[DocumentStorageService, Depends(get_document_storage_service)],
) -> DocumentProcessingService:
    return DocumentProcessingService(session, storage_service=storage_service)


def get_document_chunking_service(session: DatabaseSession) -> DocumentChunkingService:
    return DocumentChunkingService(session)


def get_document_embedding_service(session: DatabaseSession) -> DocumentEmbeddingService:
    return DocumentEmbeddingService(session)


def get_semantic_retrieval_service(session: DatabaseSession) -> SemanticRetrievalService:
    return SemanticRetrievalService(session)


def get_rag_answer_service(session: DatabaseSession) -> RAGAnswerService:
    return RAGAnswerService(session)


def get_conversation_service(session: DatabaseSession) -> ConversationService:
    return ConversationService(session)


def get_chat_message_service(session: DatabaseSession) -> ChatMessageService:
    return ChatMessageService(session)


def get_audit_log_service(session: DatabaseSession) -> AuditLogService:
    return AuditLogService(session)


async def get_authenticated_identity(
    authorization: Annotated[str | None, Header()] = None,
) -> AuthenticatedIdentity:
    token = parse_bearer_token(authorization)
    return await jwt_verifier.verify(token)


async def get_current_user(
    identity: Annotated[AuthenticatedIdentity, Depends(get_authenticated_identity)],
    session: DatabaseSession,
) -> User:
    return await UserService(session).sync_authenticated_user(identity)


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_organization_role(required_role: OrganizationRole) -> Callable[..., object]:
    async def dependency(
        organization_id: UUID,
        current_user: CurrentUser,
        session: DatabaseSession,
    ) -> OrganizationAccessContext:
        repository = OrganizationMembershipRepository(session)
        membership = await repository.get_membership_with_organization(
            organization_id=organization_id,
            user_id=current_user.id,
        )
        if membership is None:
            raise AuthorizationError("Organization access denied")

        assert_role_at_least(membership.role, required_role)
        return OrganizationAccessContext(
            user=current_user,
            organization=membership.organization,
            membership=membership,
            role=membership.role,
        )

    return dependency


require_organization_member = require_organization_role(OrganizationRole.MEMBER)
require_organization_admin = require_organization_role(OrganizationRole.ADMIN)
require_organization_owner = require_organization_role(OrganizationRole.OWNER)


async def rate_limit_search(
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
) -> None:
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    await rate_limiter.check(
        key=f"search:{access_context.organization.id}:{access_context.user.id}",
        limit=settings.rate_limit_search_requests_per_minute,
        window_seconds=60,
    )


async def rate_limit_generation(
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
) -> None:
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    await rate_limiter.check(
        key=f"generation:{access_context.organization.id}:{access_context.user.id}",
        limit=settings.rate_limit_generation_requests_per_minute,
        window_seconds=60,
    )


async def rate_limit_rebuild(
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_admin)],
) -> None:
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    await rate_limiter.check(
        key=f"rebuild:{access_context.organization.id}:{access_context.user.id}",
        limit=settings.rate_limit_rebuild_requests_per_hour,
        window_seconds=3600,
    )
