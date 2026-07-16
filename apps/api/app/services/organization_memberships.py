from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authorization import role_at_least
from app.core.exceptions import AuthorizationError, ConflictError, ResourceNotFoundError
from app.models.organization_membership import OrganizationMembership, OrganizationRole
from app.repositories.organization_memberships import OrganizationMembershipRepository
from app.repositories.organizations import OrganizationRepository
from app.repositories.users import UserRepository


class OrganizationMembershipService:
    def __init__(
        self,
        session: AsyncSession,
        membership_repository: OrganizationMembershipRepository | None = None,
        organization_repository: OrganizationRepository | None = None,
        user_repository: UserRepository | None = None,
    ) -> None:
        self.session = session
        self.membership_repository = membership_repository or OrganizationMembershipRepository(
            session
        )
        self.organization_repository = organization_repository or OrganizationRepository(session)
        self.user_repository = user_repository or UserRepository(session)

    async def add_user_to_organization(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        role: OrganizationRole = OrganizationRole.MEMBER,
    ) -> OrganizationMembership:
        organization = await self.organization_repository.get_by_id(organization_id)
        if organization is None:
            raise ResourceNotFoundError("Organization", str(organization_id))

        user = await self.user_repository.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", str(user_id))

        existing = await self.membership_repository.get_membership(
            organization_id=organization_id,
            user_id=user_id,
        )
        if existing is not None:
            raise ConflictError("User is already a member of this organization")

        try:
            membership = await self.membership_repository.create(
                organization_id=organization_id,
                user_id=user_id,
                role=role,
            )
            await self.session.commit()
            return membership
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("User is already a member of this organization") from exc
        except Exception:
            await self.session.rollback()
            raise

    async def list_organization_members(
        self,
        organization_id: UUID,
    ) -> Sequence[OrganizationMembership]:
        organization = await self.organization_repository.get_by_id(organization_id)
        if organization is None:
            raise ResourceNotFoundError("Organization", str(organization_id))

        return await self.membership_repository.list_by_organization(organization_id)

    async def update_member_role(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        role: OrganizationRole,
        acting_role: OrganizationRole | None = None,
    ) -> OrganizationMembership:
        organization = await self.organization_repository.get_by_id(organization_id)
        if organization is None:
            raise ResourceNotFoundError("Organization", str(organization_id))

        membership = await self.membership_repository.get_membership(
            organization_id=organization_id,
            user_id=user_id,
        )
        if membership is None:
            raise ResourceNotFoundError("OrganizationMembership", f"{organization_id}:{user_id}")

        if acting_role is not None:
            await self._validate_role_transition(
                organization_id=organization_id,
                target_membership=membership,
                new_role=role,
                acting_role=acting_role,
            )

        try:
            updated = await self.membership_repository.update_role(membership, role)
            await self.session.commit()
            return updated
        except Exception:
            await self.session.rollback()
            raise

    async def _validate_role_transition(
        self,
        *,
        organization_id: UUID,
        target_membership: OrganizationMembership,
        new_role: OrganizationRole,
        acting_role: OrganizationRole,
    ) -> None:
        if not role_at_least(acting_role, OrganizationRole.ADMIN):
            raise AuthorizationError("Insufficient organization permissions")

        if acting_role == OrganizationRole.ADMIN:
            if new_role == OrganizationRole.OWNER:
                raise AuthorizationError("Admins cannot assign owner role")
            if target_membership.role == OrganizationRole.OWNER:
                raise AuthorizationError("Admins cannot modify owner memberships")

        if target_membership.role == OrganizationRole.OWNER and new_role != OrganizationRole.OWNER:
            owners = [
                membership
                for membership in await self.membership_repository.list_by_organization(
                    organization_id
                )
                if membership.role == OrganizationRole.OWNER
            ]
            if len(owners) <= 1:
                raise AuthorizationError("Cannot demote the sole organization owner")
