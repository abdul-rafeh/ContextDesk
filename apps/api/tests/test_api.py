from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import (
    get_current_user,
    get_organization_membership_service,
    get_organization_service,
    require_organization_admin,
    require_organization_member,
)
from app.core.authorization import OrganizationAccessContext
from app.core.database import get_db_session
from app.core.rate_limit import InMemoryRateLimiter, RateLimitExceededError
from app.main import create_app
from app.models.organization_membership import OrganizationRole


def timestamped(**values: object) -> SimpleNamespace:
    now = datetime.now(UTC)
    return SimpleNamespace(
        id=values.pop("id", uuid4()),
        auth_user_id=values.pop("auth_user_id", uuid4()),
        created_at=now,
        updated_at=now,
        **values,
    )


def fake_user() -> SimpleNamespace:
    return timestamped(email="john@example.com", full_name="John Doe")


def fake_access_context(
    role: OrganizationRole = OrganizationRole.OWNER,
) -> OrganizationAccessContext:
    user = fake_user()
    organization = timestamped(name="Acme Inc.", slug="acme-inc")
    membership = timestamped(
        organization_id=organization.id,
        user_id=user.id,
        role=role,
        organization=organization,
        user=user,
    )
    return OrganizationAccessContext(
        user=user,  # type: ignore[arg-type]
        organization=organization,  # type: ignore[arg-type]
        membership=membership,  # type: ignore[arg-type]
        role=role,
    )


class FakeOrganizationService:
    def __init__(self) -> None:
        self.organizations: dict[UUID, SimpleNamespace] = {}
        self.created_owner_id: UUID | None = None

    async def create_organization_for_user(
        self,
        *,
        name: str,
        slug: str,
        owner: SimpleNamespace,
    ) -> SimpleNamespace:
        self.created_owner_id = owner.id
        organization = timestamped(name=name, slug=slug)
        self.organizations[organization.id] = organization
        return organization

    async def list_organizations_for_user(self, user_id: UUID) -> list[SimpleNamespace]:
        return list(self.organizations.values()) if user_id else []

    async def update_organization(
        self,
        organization_id: UUID,
        *,
        name: str | None = None,
        slug: str | None = None,
    ) -> SimpleNamespace:
        organization = self.organizations.get(organization_id) or timestamped(
            id=organization_id,
            name="Acme Inc.",
            slug="acme-inc",
        )
        if name is not None:
            organization.name = name
        if slug is not None:
            organization.slug = slug
        self.organizations[organization_id] = organization
        return organization


class FakeMembershipService:
    def __init__(self) -> None:
        self.memberships: list[SimpleNamespace] = []
        self.acting_role: OrganizationRole | None = None

    async def add_user_to_organization(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        role: OrganizationRole = OrganizationRole.MEMBER,
    ) -> SimpleNamespace:
        membership = timestamped(
            organization_id=organization_id,
            user_id=user_id,
            role=role,
        )
        self.memberships.append(membership)
        return membership

    async def list_organization_members(self, organization_id: UUID) -> list[SimpleNamespace]:
        return [
            membership
            for membership in self.memberships
            if membership.organization_id == organization_id
        ]

    async def update_member_role(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        role: OrganizationRole,
        acting_role: OrganizationRole | None = None,
    ) -> SimpleNamespace:
        self.acting_role = acting_role
        return timestamped(organization_id=organization_id, user_id=user_id, role=role)


def test_unauthenticated_organization_access_returns_401() -> None:
    client = TestClient(create_app())

    response = client.get(f"/api/v1/organizations/{uuid4()}")

    assert response.status_code == 401


def test_authenticated_user_creates_organization_without_owner_in_payload() -> None:
    app = create_app()
    service = FakeOrganizationService()
    user = fake_user()
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_organization_service] = lambda: service
    client = TestClient(app)

    response = client.post(
        "/api/v1/organizations",
        json={"name": "Acme Inc.", "slug": "acme-inc", "owner_user_id": str(uuid4())},
    )

    assert response.status_code == 422

    response = client.post(
        "/api/v1/organizations",
        json={"name": "Acme Inc.", "slug": "acme-inc"},
    )

    assert response.status_code == 201
    assert service.created_owner_id == user.id


def test_member_can_fetch_organization() -> None:
    app = create_app()
    access = fake_access_context(OrganizationRole.MEMBER)
    app.dependency_overrides[require_organization_member] = lambda: access
    client = TestClient(app)

    response = client.get(f"/api/v1/organizations/{access.organization.id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(access.organization.id)


def test_admin_can_update_organization() -> None:
    app = create_app()
    service = FakeOrganizationService()
    access = fake_access_context(OrganizationRole.ADMIN)
    app.dependency_overrides[require_organization_admin] = lambda: access
    app.dependency_overrides[get_organization_service] = lambda: service
    client = TestClient(app)

    response = client.patch(
        f"/api/v1/organizations/{access.organization.id}",
        json={"name": "Acme Updated"},
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Acme Updated"


def test_membership_update_passes_trusted_acting_role() -> None:
    app = create_app()
    service = FakeMembershipService()
    access = fake_access_context(OrganizationRole.OWNER)
    target_user_id = uuid4()
    app.dependency_overrides[require_organization_admin] = lambda: access
    app.dependency_overrides[get_organization_membership_service] = lambda: service
    client = TestClient(app)

    response = client.patch(
        f"/api/v1/organizations/{access.organization.id}/members/{target_user_id}",
        json={"role": "admin"},
    )

    assert response.status_code == 200
    assert service.acting_role == OrganizationRole.OWNER


def test_public_user_creation_is_removed() -> None:
    client = TestClient(create_app())

    response = client.post(
        "/api/v1/users",
        json={"email": "john@example.com", "full_name": "John Doe"},
    )

    assert response.status_code == 404


def test_organization_listing_uses_current_user_scope() -> None:
    app = create_app()
    service = FakeOrganizationService()
    current_user = fake_user()
    other_user = fake_user()
    app.dependency_overrides[get_current_user] = lambda: current_user
    app.dependency_overrides[get_organization_service] = lambda: service
    client = TestClient(app)

    response = client.post(
        "/api/v1/organizations",
        json={"name": "Acme Inc.", "slug": "acme-inc"},
    )
    assert response.status_code == 201

    list_response = client.get("/api/v1/organizations")
    assert list_response.status_code == 200
    assert len(list_response.json()) == 1
    assert service.created_owner_id != other_user.id


def test_auth_me_requires_authentication() -> None:
    client = TestClient(create_app())

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_auth_me_returns_user_and_memberships(monkeypatch) -> None:
    app = create_app()
    current_user = fake_user()
    organization = timestamped(name="Acme Inc.", slug="acme-inc")
    membership = timestamped(
        organization_id=organization.id,
        user_id=current_user.id,
        role=OrganizationRole.OWNER,
        organization=organization,
    )

    class FakeMembershipRepository:
        def __init__(self, _session: object) -> None:
            pass

        async def list_by_user(self, _user_id: UUID) -> list[SimpleNamespace]:
            return [membership]

    monkeypatch.setattr(
        "app.api.v1.auth.OrganizationMembershipRepository",
        FakeMembershipRepository,
    )
    app.dependency_overrides[get_current_user] = lambda: current_user
    app.dependency_overrides[get_db_session] = lambda: object()
    client = TestClient(app)

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 200
    assert response.json()["user"]["email"] == "john@example.com"
    assert response.json()["organizations"][0]["role"] == "owner"


def test_request_id_is_returned_and_security_headers_are_set() -> None:
    client = TestClient(create_app())

    response = client.get("/api/v1/health/live", headers={"X-Request-ID": "support-123"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "support-123"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"


def test_unsafe_request_id_is_replaced() -> None:
    client = TestClient(create_app())

    response = client.get("/api/v1/health/live", headers={"X-Request-ID": "../bad id"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] != "../bad id"


def test_metrics_endpoint_returns_prometheus_text() -> None:
    client = TestClient(create_app())

    response = client.get("/metrics")

    assert response.status_code == 200
    assert "contextdesk_events_total" in response.text


@pytest.mark.asyncio
async def test_rate_limiter_returns_retry_after() -> None:
    limiter = InMemoryRateLimiter()

    await limiter.check(key="generation:user", limit=1, window_seconds=60)

    try:
        await limiter.check(key="generation:user", limit=1, window_seconds=60)
    except RateLimitExceededError as exc:
        assert exc.retry_after_seconds > 0
    else:
        raise AssertionError("Expected rate limit to be exceeded")
