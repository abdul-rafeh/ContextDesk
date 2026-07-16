from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ResourceNotFoundError
from app.models.organization import Organization
from app.models.organization_membership import OrganizationRole
from app.models.user import User
from app.repositories.organization_memberships import OrganizationMembershipRepository
from app.repositories.organizations import OrganizationRepository


class OrganizationService:
    def __init__(
        self,
        session: AsyncSession,
        repository: OrganizationRepository | None = None,
        membership_repository: OrganizationMembershipRepository | None = None,
    ) -> None:
        self.session = session
        self.repository = repository or OrganizationRepository(session)
        self.membership_repository = membership_repository or OrganizationMembershipRepository(
            session
        )

    @staticmethod
    def normalize_slug(slug: str) -> str:
        return slug.strip().lower()

    async def create_organization(self, *, name: str, slug: str) -> Organization:
        normalized_slug = self.normalize_slug(slug)
        if await self.repository.get_by_slug(normalized_slug):
            raise ConflictError(f"Organization slug already exists: {normalized_slug}")

        try:
            organization = await self.repository.create(name=name.strip(), slug=normalized_slug)
            await self.session.commit()
            return organization
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(f"Organization slug already exists: {normalized_slug}") from exc
        except Exception:
            await self.session.rollback()
            raise

    async def create_organization_for_user(
        self,
        *,
        name: str,
        slug: str,
        owner: User,
    ) -> Organization:
        normalized_slug = self.normalize_slug(slug)
        if await self.repository.get_by_slug(normalized_slug):
            raise ConflictError(f"Organization slug already exists: {normalized_slug}")

        try:
            organization = await self.repository.create(name=name.strip(), slug=normalized_slug)
            await self.membership_repository.create(
                organization_id=organization.id,
                user_id=owner.id,
                role=OrganizationRole.OWNER,
            )
            await self.session.commit()
            return organization
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(f"Organization slug already exists: {normalized_slug}") from exc
        except Exception:
            await self.session.rollback()
            raise

    async def get_organization(self, organization_id: UUID) -> Organization:
        organization = await self.repository.get_by_id(organization_id)
        if organization is None:
            raise ResourceNotFoundError("Organization", str(organization_id))
        return organization

    async def list_organizations(self) -> Sequence[Organization]:
        return await self.repository.list()

    async def list_organizations_for_user(self, user_id: UUID) -> Sequence[Organization]:
        return await self.repository.list_by_user_id(user_id)

    async def update_organization(
        self,
        organization_id: UUID,
        *,
        name: str | None = None,
        slug: str | None = None,
    ) -> Organization:
        organization = await self.get_organization(organization_id)
        normalized_slug = self.normalize_slug(slug) if slug is not None else None

        if normalized_slug is not None:
            existing = await self.repository.get_by_slug(normalized_slug)
            if existing is not None and existing.id != organization_id:
                raise ConflictError(f"Organization slug already exists: {normalized_slug}")

        try:
            updated = await self.repository.update(
                organization,
                name=name.strip() if name is not None else None,
                slug=normalized_slug,
            )
            await self.session.commit()
            return updated
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("Organization update conflicts with an existing record") from exc
        except Exception:
            await self.session.rollback()
            raise
