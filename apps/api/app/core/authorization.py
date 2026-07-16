from dataclasses import dataclass

from app.core.exceptions import AuthorizationError
from app.models.organization import Organization
from app.models.organization_membership import OrganizationMembership, OrganizationRole
from app.models.user import User

ROLE_RANK: dict[OrganizationRole, int] = {
    OrganizationRole.MEMBER: 1,
    OrganizationRole.ADMIN: 2,
    OrganizationRole.OWNER: 3,
}


@dataclass(frozen=True)
class OrganizationAccessContext:
    user: User
    organization: Organization
    membership: OrganizationMembership
    role: OrganizationRole


def role_at_least(actual: OrganizationRole, required: OrganizationRole) -> bool:
    return ROLE_RANK[actual] >= ROLE_RANK[required]


def assert_role_at_least(actual: OrganizationRole, required: OrganizationRole) -> None:
    if not role_at_least(actual, required):
        raise AuthorizationError("Insufficient organization permissions")
