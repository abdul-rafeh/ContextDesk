from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Organization
from app.models.organization_membership import OrganizationMembership


class OrganizationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, *, name: str, slug: str) -> Organization:
        organization = Organization(name=name, slug=slug)
        self.session.add(organization)
        await self.session.flush()
        await self.session.refresh(organization)
        return organization

    async def get_by_id(self, organization_id: UUID) -> Organization | None:
        return await self.session.get(Organization, organization_id)

    async def get_by_slug(self, slug: str) -> Organization | None:
        result = await self.session.execute(select(Organization).where(Organization.slug == slug))
        return result.scalar_one_or_none()

    async def list(self) -> Sequence[Organization]:
        result = await self.session.execute(select(Organization).order_by(Organization.name))
        return result.scalars().all()

    async def list_by_user_id(self, user_id: UUID) -> Sequence[Organization]:
        result = await self.session.execute(
            select(Organization)
            .join(OrganizationMembership)
            .where(OrganizationMembership.user_id == user_id)
            .order_by(Organization.name)
        )
        return result.scalars().all()

    async def update(
        self,
        organization: Organization,
        *,
        name: str | None = None,
        slug: str | None = None,
    ) -> Organization:
        if name is not None:
            organization.name = name
        if slug is not None:
            organization.slug = slug
        await self.session.flush()
        await self.session.refresh(organization)
        return organization
