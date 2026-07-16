from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.exceptions import AuthorizationError, ConflictError
from app.models.organization_membership import OrganizationRole
from app.schemas.auth import AuthenticatedIdentity
from app.services.organization_memberships import OrganizationMembershipService
from app.services.organizations import OrganizationService
from app.services.users import UserService


class FakeSession:
    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1


def timestamped(**values: object) -> SimpleNamespace:
    now = datetime.now(UTC)
    return SimpleNamespace(
        id=values.pop("id", uuid4()),
        created_at=now,
        updated_at=now,
        **values,
    )


class FakeOrganizationRepository:
    def __init__(self) -> None:
        self.organizations: dict[object, SimpleNamespace] = {}

    async def create(self, *, name: str, slug: str) -> SimpleNamespace:
        organization = timestamped(name=name, slug=slug)
        self.organizations[organization.id] = organization
        return organization

    async def get_by_id(self, organization_id: object) -> SimpleNamespace | None:
        return self.organizations.get(organization_id)

    async def get_by_slug(self, slug: str) -> SimpleNamespace | None:
        return next(
            (
                organization
                for organization in self.organizations.values()
                if organization.slug == slug
            ),
            None,
        )

    async def list(self) -> list[SimpleNamespace]:
        return list(self.organizations.values())

    async def list_by_user_id(self, user_id: object) -> list[SimpleNamespace]:
        return list(self.organizations.values()) if user_id else []


class FakeUserRepository:
    def __init__(self) -> None:
        self.users: dict[object, SimpleNamespace] = {}

    async def create(
        self,
        *,
        email: str,
        full_name: str | None = None,
        auth_user_id: object | None = None,
    ) -> SimpleNamespace:
        user = timestamped(email=email, full_name=full_name, auth_user_id=auth_user_id)
        self.users[user.id] = user
        return user

    async def get_by_id(self, user_id: object) -> SimpleNamespace | None:
        return self.users.get(user_id)

    async def get_by_email(self, email: str) -> SimpleNamespace | None:
        return next((user for user in self.users.values() if user.email == email), None)

    async def get_by_auth_user_id(self, auth_user_id: object) -> SimpleNamespace | None:
        return next(
            (user for user in self.users.values() if user.auth_user_id == auth_user_id),
            None,
        )

    async def list(self) -> list[SimpleNamespace]:
        return list(self.users.values())

    async def update(
        self,
        user: SimpleNamespace,
        *,
        email: str | None = None,
        full_name: str | None = None,
        auth_user_id: object | None = None,
    ) -> SimpleNamespace:
        if email is not None:
            user.email = email
        if full_name is not None:
            user.full_name = full_name
        if auth_user_id is not None:
            user.auth_user_id = auth_user_id
        return user


class FakeMembershipRepository:
    def __init__(self) -> None:
        self.memberships: dict[tuple[object, object], SimpleNamespace] = {}

    async def create(
        self,
        *,
        organization_id: object,
        user_id: object,
        role: OrganizationRole = OrganizationRole.MEMBER,
    ) -> SimpleNamespace:
        membership = timestamped(
            organization_id=organization_id,
            user_id=user_id,
            role=role,
        )
        self.memberships[(organization_id, user_id)] = membership
        return membership

    async def get_membership(
        self,
        *,
        organization_id: object,
        user_id: object,
    ) -> SimpleNamespace | None:
        return self.memberships.get((organization_id, user_id))

    async def list_by_organization(self, organization_id: object) -> list[SimpleNamespace]:
        return [
            membership for key, membership in self.memberships.items() if key[0] == organization_id
        ]

    async def update_role(
        self,
        membership: SimpleNamespace,
        role: OrganizationRole,
    ) -> SimpleNamespace:
        membership.role = role
        return membership


@pytest.mark.asyncio
async def test_create_organization() -> None:
    session = FakeSession()
    repo = FakeOrganizationRepository()
    service = OrganizationService(session, repo)  # type: ignore[arg-type]

    organization = await service.create_organization(name="Acme Inc.", slug="acme-inc")

    assert organization.name == "Acme Inc."
    assert organization.slug == "acme-inc"
    assert session.commits == 1


@pytest.mark.asyncio
async def test_authenticated_user_creates_organization_and_owner_membership() -> None:
    session = FakeSession()
    organization_repo = FakeOrganizationRepository()
    membership_repo = FakeMembershipRepository()
    owner = timestamped(email="owner@example.com", full_name="Owner")
    service = OrganizationService(
        session,
        organization_repo,  # type: ignore[arg-type]
        membership_repo,  # type: ignore[arg-type]
    )

    organization = await service.create_organization_for_user(
        name="Acme Inc.",
        slug="acme-inc",
        owner=owner,  # type: ignore[arg-type]
    )

    membership = await membership_repo.get_membership(
        organization_id=organization.id,
        user_id=owner.id,
    )
    assert membership is not None
    assert membership.role == OrganizationRole.OWNER
    assert session.commits == 1


@pytest.mark.asyncio
async def test_duplicate_organization_slug_rejected() -> None:
    session = FakeSession()
    repo = FakeOrganizationRepository()
    service = OrganizationService(session, repo)  # type: ignore[arg-type]
    await service.create_organization(name="Acme Inc.", slug="acme-inc")

    with pytest.raises(ConflictError):
        await service.create_organization(name="Acme Two", slug="acme-inc")


@pytest.mark.asyncio
async def test_organization_slug_normalization() -> None:
    session = FakeSession()
    repo = FakeOrganizationRepository()
    service = OrganizationService(session, repo)  # type: ignore[arg-type]

    organization = await service.create_organization(name="Acme Inc.", slug=" Acme-Inc ")

    assert organization.slug == "acme-inc"


@pytest.mark.asyncio
async def test_create_user() -> None:
    session = FakeSession()
    repo = FakeUserRepository()
    service = UserService(session, repo)  # type: ignore[arg-type]

    user = await service.create_user(email="John@Example.COM", full_name="John Doe")

    assert user.email == "john@example.com"
    assert user.full_name == "John Doe"


@pytest.mark.asyncio
async def test_first_authenticated_request_creates_application_user() -> None:
    session = FakeSession()
    repo = FakeUserRepository()
    service = UserService(session, repo)  # type: ignore[arg-type]
    auth_user_id = uuid4()

    user = await service.sync_authenticated_user(
        AuthenticatedIdentity(
            auth_user_id=auth_user_id,
            email="John@Example.COM",
            expires_at=datetime.now(UTC),
            full_name="John Doe",
        )
    )

    assert user.auth_user_id == auth_user_id
    assert user.email == "john@example.com"
    assert session.commits == 1


@pytest.mark.asyncio
async def test_repeated_authenticated_request_returns_same_user() -> None:
    session = FakeSession()
    repo = FakeUserRepository()
    service = UserService(session, repo)  # type: ignore[arg-type]
    auth_user_id = uuid4()
    identity = AuthenticatedIdentity(
        auth_user_id=auth_user_id,
        email="john@example.com",
        expires_at=datetime.now(UTC),
    )

    first_user = await service.sync_authenticated_user(identity)
    second_user = await service.sync_authenticated_user(identity)

    assert second_user.id == first_user.id
    assert len(repo.users) == 1


@pytest.mark.asyncio
async def test_existing_development_user_is_linked_by_email() -> None:
    session = FakeSession()
    repo = FakeUserRepository()
    existing_user = await repo.create(email="john@example.com", auth_user_id=None)
    service = UserService(session, repo)  # type: ignore[arg-type]
    auth_user_id = uuid4()

    user = await service.sync_authenticated_user(
        AuthenticatedIdentity(
            auth_user_id=auth_user_id,
            email="JOHN@example.com",
            expires_at=datetime.now(UTC),
        )
    )

    assert user.id == existing_user.id
    assert user.auth_user_id == auth_user_id


@pytest.mark.asyncio
async def test_duplicate_user_email_rejected() -> None:
    session = FakeSession()
    repo = FakeUserRepository()
    service = UserService(session, repo)  # type: ignore[arg-type]
    await service.create_user(email="john@example.com")

    with pytest.raises(ConflictError):
        await service.create_user(email="JOHN@example.com")


@pytest.mark.asyncio
async def test_add_member() -> None:
    session = FakeSession()
    organization_repo = FakeOrganizationRepository()
    user_repo = FakeUserRepository()
    membership_repo = FakeMembershipRepository()
    organization = await organization_repo.create(name="Acme Inc.", slug="acme-inc")
    user = await user_repo.create(email="john@example.com")
    service = OrganizationMembershipService(
        session,
        membership_repository=membership_repo,  # type: ignore[arg-type]
        organization_repository=organization_repo,  # type: ignore[arg-type]
        user_repository=user_repo,  # type: ignore[arg-type]
    )

    membership = await service.add_user_to_organization(
        organization_id=organization.id,
        user_id=user.id,
        role=OrganizationRole.ADMIN,
    )

    assert membership.role == OrganizationRole.ADMIN
    assert session.commits == 1


@pytest.mark.asyncio
async def test_duplicate_membership_rejected() -> None:
    session = FakeSession()
    organization_repo = FakeOrganizationRepository()
    user_repo = FakeUserRepository()
    membership_repo = FakeMembershipRepository()
    organization = await organization_repo.create(name="Acme Inc.", slug="acme-inc")
    user = await user_repo.create(email="john@example.com")
    service = OrganizationMembershipService(
        session,
        membership_repository=membership_repo,  # type: ignore[arg-type]
        organization_repository=organization_repo,  # type: ignore[arg-type]
        user_repository=user_repo,  # type: ignore[arg-type]
    )
    await service.add_user_to_organization(organization_id=organization.id, user_id=user.id)

    with pytest.raises(ConflictError):
        await service.add_user_to_organization(organization_id=organization.id, user_id=user.id)


@pytest.mark.asyncio
async def test_update_member_role() -> None:
    session = FakeSession()
    organization_repo = FakeOrganizationRepository()
    user_repo = FakeUserRepository()
    membership_repo = FakeMembershipRepository()
    organization = await organization_repo.create(name="Acme Inc.", slug="acme-inc")
    user = await user_repo.create(email="john@example.com")
    service = OrganizationMembershipService(
        session,
        membership_repository=membership_repo,  # type: ignore[arg-type]
        organization_repository=organization_repo,  # type: ignore[arg-type]
        user_repository=user_repo,  # type: ignore[arg-type]
    )
    await service.add_user_to_organization(organization_id=organization.id, user_id=user.id)

    membership = await service.update_member_role(
        organization_id=organization.id,
        user_id=user.id,
        role=OrganizationRole.OWNER,
    )

    assert membership.role == OrganizationRole.OWNER


@pytest.mark.asyncio
async def test_admin_cannot_promote_member_to_owner() -> None:
    session = FakeSession()
    organization_repo = FakeOrganizationRepository()
    user_repo = FakeUserRepository()
    membership_repo = FakeMembershipRepository()
    organization = await organization_repo.create(name="Acme Inc.", slug="acme-inc")
    user = await user_repo.create(email="john@example.com")
    service = OrganizationMembershipService(
        session,
        membership_repository=membership_repo,  # type: ignore[arg-type]
        organization_repository=organization_repo,  # type: ignore[arg-type]
        user_repository=user_repo,  # type: ignore[arg-type]
    )
    await service.add_user_to_organization(organization_id=organization.id, user_id=user.id)

    with pytest.raises(AuthorizationError):
        await service.update_member_role(
            organization_id=organization.id,
            user_id=user.id,
            role=OrganizationRole.OWNER,
            acting_role=OrganizationRole.ADMIN,
        )


@pytest.mark.asyncio
async def test_owner_can_change_member_to_admin() -> None:
    session = FakeSession()
    organization_repo = FakeOrganizationRepository()
    user_repo = FakeUserRepository()
    membership_repo = FakeMembershipRepository()
    organization = await organization_repo.create(name="Acme Inc.", slug="acme-inc")
    user = await user_repo.create(email="john@example.com")
    service = OrganizationMembershipService(
        session,
        membership_repository=membership_repo,  # type: ignore[arg-type]
        organization_repository=organization_repo,  # type: ignore[arg-type]
        user_repository=user_repo,  # type: ignore[arg-type]
    )
    await service.add_user_to_organization(organization_id=organization.id, user_id=user.id)

    membership = await service.update_member_role(
        organization_id=organization.id,
        user_id=user.id,
        role=OrganizationRole.ADMIN,
        acting_role=OrganizationRole.OWNER,
    )

    assert membership.role == OrganizationRole.ADMIN
