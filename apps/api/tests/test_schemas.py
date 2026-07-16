from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models.organization_membership import OrganizationRole
from app.schemas.organization import OrganizationCreate
from app.schemas.organization_membership import OrganizationMembershipCreate
from app.schemas.user import UserCreate


def test_invalid_email_rejected() -> None:
    with pytest.raises(ValidationError):
        UserCreate(email="not-an-email")


def test_invalid_slug_rejected() -> None:
    with pytest.raises(ValidationError):
        OrganizationCreate(name="Acme Inc.", slug="-bad-slug")


def test_valid_membership_roles_accepted() -> None:
    payload = OrganizationMembershipCreate(user_id=uuid4(), role=OrganizationRole.ADMIN)

    assert payload.role == OrganizationRole.ADMIN


def test_invalid_membership_role_rejected() -> None:
    with pytest.raises(ValidationError):
        OrganizationMembershipCreate(user_id=uuid4(), role="super-admin")
