from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.dependencies import (
    CurrentUser,
    get_organization_service,
    require_organization_admin,
    require_organization_member,
)
from app.core.authorization import OrganizationAccessContext
from app.schemas.organization import OrganizationCreate, OrganizationRead, OrganizationUpdate
from app.services.organizations import OrganizationService

router = APIRouter(prefix="/organizations", tags=["organizations"])

OrganizationServiceDep = Annotated[OrganizationService, Depends(get_organization_service)]


@router.post("", response_model=OrganizationRead, status_code=status.HTTP_201_CREATED)
async def create_organization(
    payload: OrganizationCreate,
    service: OrganizationServiceDep,
    current_user: CurrentUser,
) -> OrganizationRead:
    organization = await service.create_organization_for_user(
        name=payload.name,
        slug=payload.slug,
        owner=current_user,
    )
    return OrganizationRead.model_validate(organization)


@router.get("", response_model=list[OrganizationRead])
async def list_organizations(
    service: OrganizationServiceDep,
    current_user: CurrentUser,
) -> list[OrganizationRead]:
    organizations = await service.list_organizations_for_user(current_user.id)
    return [OrganizationRead.model_validate(organization) for organization in organizations]


@router.get("/{organization_id}", response_model=OrganizationRead)
async def get_organization(
    organization_id: UUID,
    access: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
) -> OrganizationRead:
    return OrganizationRead.model_validate(access.organization)


@router.patch("/{organization_id}", response_model=OrganizationRead)
async def update_organization(
    organization_id: UUID,
    payload: OrganizationUpdate,
    service: OrganizationServiceDep,
    _access: Annotated[OrganizationAccessContext, Depends(require_organization_admin)],
) -> OrganizationRead:
    organization = await service.update_organization(
        organization_id,
        name=payload.name,
        slug=payload.slug,
    )
    return OrganizationRead.model_validate(organization)
