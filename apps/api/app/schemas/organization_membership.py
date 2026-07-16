from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.organization_membership import OrganizationRole


class OrganizationMembershipCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    user_id: UUID
    role: OrganizationRole = OrganizationRole.MEMBER


class OrganizationMembershipUpdate(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    role: OrganizationRole


class OrganizationMembershipRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    user_id: UUID
    role: OrganizationRole
    created_at: datetime
    updated_at: datetime
