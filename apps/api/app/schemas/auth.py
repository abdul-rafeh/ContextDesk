from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr

from app.models.organization_membership import OrganizationRole
from app.schemas.user import UserRead


class AuthenticatedIdentity(BaseModel):
    model_config = ConfigDict(frozen=True)

    auth_user_id: UUID
    email: EmailStr
    role_claim: str | None = None
    issued_at: datetime | None = None
    expires_at: datetime
    full_name: str | None = None


class AuthOrganizationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    role: OrganizationRole


class AuthMeRead(BaseModel):
    user: UserRead
    organizations: list[AuthOrganizationRead]
