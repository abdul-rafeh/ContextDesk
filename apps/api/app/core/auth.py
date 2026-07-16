from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
import jwt
from jwt import PyJWK, PyJWTError

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError
from app.schemas.auth import AuthenticatedIdentity

logger = logging.getLogger(__name__)


class SupabaseJWTVerifier:
    def __init__(self) -> None:
        self.settings = get_settings()
        self._jwks: dict[str, Any] | None = None
        self._jwks_expires_at: datetime | None = None

    async def verify(self, token: str) -> AuthenticatedIdentity:
        if not self.settings.resolved_supabase_jwks_url:
            logger.warning("jwt_verification_failed category=missing_jwks_config")
            raise AuthenticationError("Authentication is not configured")

        try:
            header = jwt.get_unverified_header(token)
        except PyJWTError as exc:
            logger.info("jwt_verification_failed category=malformed_header")
            raise AuthenticationError("Invalid authentication token") from exc

        kid = header.get("kid")
        if not kid:
            logger.info("jwt_verification_failed category=missing_kid")
            raise AuthenticationError("Invalid authentication token")

        algorithm = header.get("alg")
        if algorithm not in {"RS256", "ES256"}:
            logger.info("jwt_verification_failed category=unsupported_alg")
            raise AuthenticationError("Invalid authentication token")

        key = await self._get_signing_key(kid)
        if key is None:
            await self._refresh_jwks()
            key = await self._get_signing_key(kid, allow_cached=True)

        if key is None:
            logger.info("jwt_verification_failed category=unknown_kid")
            raise AuthenticationError("Invalid authentication token")

        try:
            claims = jwt.decode(
                token,
                key.key,
                algorithms=["RS256", "ES256"],
                issuer=self.settings.resolved_supabase_jwt_issuer,
                audience=self.settings.supabase_jwt_audience or None,
                options={"require": ["exp", "sub"]},
            )
        except PyJWTError as exc:
            logger.info("jwt_verification_failed category=invalid_claims")
            raise AuthenticationError("Invalid authentication token") from exc

        try:
            auth_user_id = UUID(str(claims["sub"]))
        except (KeyError, ValueError) as exc:
            logger.info("jwt_verification_failed category=invalid_sub")
            raise AuthenticationError("Invalid authentication token") from exc

        email = claims.get("email")
        if not email:
            logger.info("jwt_verification_failed category=missing_email")
            raise AuthenticationError("Invalid authentication token")

        user_metadata = claims.get("user_metadata") or {}
        full_name = user_metadata.get("full_name") or user_metadata.get("name")

        return AuthenticatedIdentity(
            auth_user_id=auth_user_id,
            email=email,
            role_claim=claims.get("role"),
            issued_at=self._timestamp_to_datetime(claims.get("iat")),
            expires_at=self._timestamp_to_datetime(claims["exp"]) or datetime.now(UTC),
            full_name=full_name,
        )

    async def _get_signing_key(self, kid: str, *, allow_cached: bool = False) -> PyJWK | None:
        jwks = await self._get_jwks(allow_cached=allow_cached)
        for key_data in jwks.get("keys", []):
            if key_data.get("kid") == kid:
                return PyJWK.from_dict(key_data)
        return None

    async def _get_jwks(self, *, allow_cached: bool = False) -> dict[str, Any]:
        now = datetime.now(UTC)
        if (
            self._jwks is not None
            and self._jwks_expires_at is not None
            and (allow_cached or self._jwks_expires_at > now)
        ):
            return self._jwks
        return await self._refresh_jwks()

    async def _refresh_jwks(self) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(self.settings.resolved_supabase_jwks_url)
                response.raise_for_status()
                jwks = response.json()
        except Exception as exc:
            logger.warning("jwt_verification_failed category=jwks_fetch_failed")
            raise AuthenticationError("Authentication is unavailable") from exc

        self._jwks = jwks
        self._jwks_expires_at = datetime.now(UTC) + timedelta(
            seconds=self.settings.supabase_jwks_cache_ttl_seconds
        )
        return jwks

    @staticmethod
    def _timestamp_to_datetime(value: Any) -> datetime | None:
        if value is None:
            return None
        return datetime.fromtimestamp(int(value), UTC)


def parse_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise AuthenticationError("Authentication required")

    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token or " " in token:
        raise AuthenticationError("Invalid authorization header")
    return token


jwt_verifier = SupabaseJWTVerifier()
