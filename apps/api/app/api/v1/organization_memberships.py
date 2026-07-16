from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.dependencies import (
    get_organization_membership_service,
    require_organization_admin,
    require_organization_member,
)
from app.core.authorization import OrganizationAccessContext
from app.schemas.organization_membership import (
    OrganizationMembershipCreate,
    OrganizationMembershipRead,
    OrganizationMembershipUpdate,
)
from app.services.organization_memberships import OrganizationMembershipService

router = APIRouter(prefix="/organizations/{organization_id}/members", tags=["memberships"])

MembershipServiceDep = Annotated[
    OrganizationMembershipService,
    Depends(get_organization_membership_service),
]


@router.post("", response_model=OrganizationMembershipRead, status_code=status.HTTP_201_CREATED)
async def add_organization_member(
    organization_id: UUID,
    payload: OrganizationMembershipCreate,
    service: MembershipServiceDep,
    _access: Annotated[OrganizationAccessContext, Depends(require_organization_admin)],
) -> OrganizationMembershipRead:
    membership = await service.add_user_to_organization(
        organization_id=organization_id,
        user_id=payload.user_id,
        role=payload.role,
    )
    return OrganizationMembershipRead.model_validate(membership)


@router.get("", response_model=list[OrganizationMembershipRead])
async def list_organization_members(
    organization_id: UUID,
    service: MembershipServiceDep,
    _access: Annotated[OrganizationAccessContext, Depends(require_organization_member)],
) -> list[OrganizationMembershipRead]:
    memberships = await service.list_organization_members(organization_id)
    return [OrganizationMembershipRead.model_validate(membership) for membership in memberships]


@router.patch("/{user_id}", response_model=OrganizationMembershipRead)
async def update_organization_member(
    organization_id: UUID,
    user_id: UUID,
    payload: OrganizationMembershipUpdate,
    service: MembershipServiceDep,
    access: Annotated[OrganizationAccessContext, Depends(require_organization_admin)],
) -> OrganizationMembershipRead:
    membership = await service.update_member_role(
        organization_id=organization_id,
        user_id=user_id,
        role=payload.role,
        acting_role=access.role,
    )
    return OrganizationMembershipRead.model_validate(membership)
