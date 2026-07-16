import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from app.core.auth import SupabaseJWTVerifier, parse_bearer_token
from app.core.exceptions import AuthenticationError


def make_keypair(kid: str) -> tuple[object, dict[str, object]]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    public_jwk["kid"] = kid
    public_jwk["alg"] = "RS256"
    public_jwk["use"] = "sig"
    return private_key, public_jwk


def make_verifier(
    jwks: dict[str, object],
    *,
    audience: str = "authenticated",
) -> SupabaseJWTVerifier:
    verifier = SupabaseJWTVerifier()
    verifier.settings = SimpleNamespace(
        resolved_supabase_jwks_url="https://example.supabase.co/auth/v1/.well-known/jwks.json",
        resolved_supabase_jwt_issuer="https://example.supabase.co/auth/v1",
        supabase_jwt_audience=audience,
        supabase_jwks_cache_ttl_seconds=600,
    )
    verifier._jwks = jwks
    verifier._jwks_expires_at = datetime.now(UTC) + timedelta(minutes=10)
    return verifier


def make_token(
    private_key: object,
    kid: str,
    *,
    issuer: str = "https://example.supabase.co/auth/v1",
    audience: str = "authenticated",
    expires_delta: timedelta = timedelta(minutes=10),
    subject: str | None = None,
    email: str = "john@example.com",
) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": subject or str(uuid4()),
            "email": email,
            "iss": issuer,
            "aud": audience,
            "iat": int(now.timestamp()),
            "exp": int((now + expires_delta).timestamp()),
            "role": "authenticated",
            "user_metadata": {"full_name": "John Doe"},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": kid},
    )


def test_missing_authorization_header_returns_authentication_error() -> None:
    with pytest.raises(AuthenticationError):
        parse_bearer_token(None)


def test_malformed_bearer_header_returns_authentication_error() -> None:
    with pytest.raises(AuthenticationError):
        parse_bearer_token("Bearer token extra")


@pytest.mark.asyncio
async def test_valid_verified_token_creates_authenticated_identity() -> None:
    private_key, public_jwk = make_keypair("key-1")
    verifier = make_verifier({"keys": [public_jwk]})
    token = make_token(private_key, "key-1")

    identity = await verifier.verify(token)

    assert identity.email == "john@example.com"
    assert identity.full_name == "John Doe"
    assert identity.role_claim == "authenticated"


@pytest.mark.asyncio
async def test_expired_token_rejected() -> None:
    private_key, public_jwk = make_keypair("key-1")
    verifier = make_verifier({"keys": [public_jwk]})
    token = make_token(private_key, "key-1", expires_delta=timedelta(minutes=-1))

    with pytest.raises(AuthenticationError):
        await verifier.verify(token)


@pytest.mark.asyncio
async def test_invalid_issuer_rejected() -> None:
    private_key, public_jwk = make_keypair("key-1")
    verifier = make_verifier({"keys": [public_jwk]})
    token = make_token(private_key, "key-1", issuer="https://evil.example.com")

    with pytest.raises(AuthenticationError):
        await verifier.verify(token)


@pytest.mark.asyncio
async def test_invalid_audience_rejected() -> None:
    private_key, public_jwk = make_keypair("key-1")
    verifier = make_verifier({"keys": [public_jwk]})
    token = make_token(private_key, "key-1", audience="wrong-audience")

    with pytest.raises(AuthenticationError):
        await verifier.verify(token)


@pytest.mark.asyncio
async def test_unknown_signing_key_rejected() -> None:
    private_key, public_jwk = make_keypair("key-1")
    verifier = make_verifier({"keys": [public_jwk]})
    token = make_token(private_key, "missing-key")

    with pytest.raises(AuthenticationError):
        await verifier.verify(token)


@pytest.mark.asyncio
async def test_invalid_token_value_not_in_error_message() -> None:
    verifier = make_verifier({"keys": []})
    token = "not.a.jwt"

    with pytest.raises(AuthenticationError) as exc_info:
        await verifier.verify(token)

    assert token not in str(exc_info.value)
