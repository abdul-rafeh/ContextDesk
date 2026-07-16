from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    get_audit_log_service,
    get_document_processing_service,
    rate_limit_rebuild,
    require_organization_admin,
    require_organization_owner,
)
from app.core.authorization import OrganizationAccessContext
from app.models.audit_log import AuditOutcome
from app.models.document_processing_job import DocumentProcessingJobStatus
from app.schemas.operations import AuditLogListResponse, AuditLogRead, JobListResponse, JobRead
from app.services.audit_logs import AuditLogService
from app.services.document_processing import DocumentProcessingService

router = APIRouter(prefix="/organizations/{organization_id}", tags=["operations"])


@router.get("/jobs", response_model=JobListResponse)
async def list_jobs(
    organization_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_admin)],
    service: Annotated[DocumentProcessingService, Depends(get_document_processing_service)],
    status_filter: Annotated[DocumentProcessingJobStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> JobListResponse:
    _ = organization_id
    jobs = await service.list_jobs(
        organization_id=access_context.organization.id,
        status=status_filter,
        limit=limit,
        offset=offset,
    )
    return JobListResponse(
        jobs=[JobRead.model_validate(job) for job in jobs],
        limit=limit,
        offset=offset,
    )


@router.get("/jobs/{job_id}", response_model=JobRead)
async def get_job(
    organization_id: UUID,
    job_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_admin)],
    service: Annotated[DocumentProcessingService, Depends(get_document_processing_service)],
) -> JobRead:
    _ = organization_id
    job = await service.get_job(
        organization_id=access_context.organization.id,
        job_id=job_id,
    )
    return JobRead.model_validate(job)


@router.post("/jobs/{job_id}/retry", response_model=JobRead)
async def retry_job(
    organization_id: UUID,
    job_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_admin)],
    service: Annotated[DocumentProcessingService, Depends(get_document_processing_service)],
    audit_service: Annotated[AuditLogService, Depends(get_audit_log_service)],
    _rate_limit: Annotated[None, Depends(rate_limit_rebuild)],
) -> JobRead:
    _ = organization_id
    job = await service.retry_job_for_access(access_context=access_context, job_id=job_id)
    await audit_service.record(
        organization_id=access_context.organization.id,
        actor_user_id=access_context.user.id,
        action="job.retry",
        resource_type="document_processing_job",
        resource_id=job.id,
        outcome=AuditOutcome.SUCCESS,
        metadata={"document_id": str(job.document_id), "job_status": job.status.value},
    )
    await audit_service.session.commit()
    return JobRead.model_validate(job)


@router.get("/audit-logs", response_model=AuditLogListResponse)
async def list_audit_logs(
    organization_id: UUID,
    access_context: Annotated[OrganizationAccessContext, Depends(require_organization_owner)],
    service: Annotated[AuditLogService, Depends(get_audit_log_service)],
    action: Annotated[str | None, Query(max_length=100)] = None,
    resource_type: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AuditLogListResponse:
    _ = organization_id
    audit_logs = await service.list_for_organization(
        organization_id=access_context.organization.id,
        action=action,
        resource_type=resource_type,
        limit=limit,
        offset=offset,
    )
    return AuditLogListResponse(
        audit_logs=[AuditLogRead.model_validate(log) for log in audit_logs],
        limit=limit,
        offset=offset,
    )
