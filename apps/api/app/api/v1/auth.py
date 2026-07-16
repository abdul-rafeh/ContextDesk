from fastapi import APIRouter

from app.api.dependencies import CurrentUser, DatabaseSession
from app.repositories.organization_memberships import OrganizationMembershipRepository
from app.schemas.auth import AuthMeRead, AuthOrganizationRead
from app.schemas.user import UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me", response_model=AuthMeRead)
async def get_me(current_user: CurrentUser, session: DatabaseSession) -> AuthMeRead:
    memberships = await OrganizationMembershipRepository(session).list_by_user(current_user.id)
    organizations = [
        AuthOrganizationRead(
            id=membership.organization.id,
            name=membership.organization.name,
            slug=membership.organization.slug,
            role=membership.role,
        )
        for membership in memberships
    ]
    return AuthMeRead(user=UserRead.model_validate(current_user), organizations=organizations)
