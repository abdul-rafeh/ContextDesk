from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.organization_membership import OrganizationMembership, OrganizationRole


class OrganizationMembershipRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        role: OrganizationRole = OrganizationRole.MEMBER,
    ) -> OrganizationMembership:
        membership = OrganizationMembership(
            organization_id=organization_id,
            user_id=user_id,
            role=role,
        )
        self.session.add(membership)
        await self.session.flush()
        await self.session.refresh(membership)
        return membership

    async def get_by_id(self, membership_id: UUID) -> OrganizationMembership | None:
        return await self.session.get(OrganizationMembership, membership_id)

    async def get_membership(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
    ) -> OrganizationMembership | None:
        result = await self.session.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_membership_with_organization(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
    ) -> OrganizationMembership | None:
        result = await self.session.execute(
            select(OrganizationMembership)
            .options(selectinload(OrganizationMembership.organization))
            .where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_by_organization(self, organization_id: UUID) -> Sequence[OrganizationMembership]:
        result = await self.session.execute(
            select(OrganizationMembership)
            .options(selectinload(OrganizationMembership.user))
            .where(OrganizationMembership.organization_id == organization_id)
            .order_by(OrganizationMembership.created_at)
        )
        return result.scalars().all()

    async def list_by_user(self, user_id: UUID) -> Sequence[OrganizationMembership]:
        result = await self.session.execute(
            select(OrganizationMembership)
            .options(selectinload(OrganizationMembership.organization))
            .where(OrganizationMembership.user_id == user_id)
            .order_by(OrganizationMembership.created_at)
        )
        return result.scalars().all()

    async def update_role(
        self,
        membership: OrganizationMembership,
        role: OrganizationRole,
    ) -> OrganizationMembership:
        membership.role = role
        await self.session.flush()
        await self.session.refresh(membership)
        return membership
