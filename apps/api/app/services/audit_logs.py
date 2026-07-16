from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.request_context import current_request_id
from app.models.audit_log import AuditLog, AuditOutcome
from app.repositories.audit_logs import AuditLogRepository

ALLOWED_METADATA_KEYS = {"status", "error_category", "document_id", "job_status"}


class AuditLogService:
    def __init__(
        self,
        session: AsyncSession,
        repository: AuditLogRepository | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.session = session
        self.repository = repository or AuditLogRepository(session)
        self.settings = settings or get_settings()

    async def record(
        self,
        *,
        organization_id: UUID,
        actor_user_id: UUID | None,
        action: str,
        resource_type: str,
        resource_id: UUID | None,
        outcome: AuditOutcome,
        metadata: dict[str, object] | None = None,
    ) -> AuditLog | None:
        if not self.settings.audit_logging_enabled:
            return None
        safe_metadata = {
            key: value for key, value in (metadata or {}).items() if key in ALLOWED_METADATA_KEYS
        }
        return await self.repository.create(
            AuditLog(
                organization_id=organization_id,
                actor_user_id=actor_user_id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                outcome=outcome,
                request_id=current_request_id(),
                metadata_json=safe_metadata,
            )
        )

    async def list_for_organization(
        self,
        *,
        organization_id: UUID,
        action: str | None,
        resource_type: str | None,
        limit: int,
        offset: int,
    ) -> list[AuditLog]:
        return list(
            await self.repository.list_for_organization(
                organization_id=organization_id,
                action=action,
                resource_type=resource_type,
                limit=limit,
                offset=offset,
            )
        )
